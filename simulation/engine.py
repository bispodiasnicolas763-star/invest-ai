from config.settings import MAX_EXPOSURE_PERCENT
from core.risk.manager import (
    RiskAuthorization,
    RiskBlockedError,
    RiskManager,
)
import sqlite3
import json
from collections.abc import Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path

from investai_risk.portfolio import PortfolioLimits, PortfolioRiskManager


class SimulationError(Exception):
    pass


class RiskAuthorizationError(SimulationError):
    """Risk Gate recusou a abertura na fronteira do SimulationEngine."""


# Tolerancia entre o preco usado na emissao da autorizacao e o preco
# informado na abertura (o mercado pode se mover entre os dois instantes).
AUTHORIZATION_PRICE_TOLERANCE = 0.01

# Tolerancia numerica para comparacao de quantidades aprovadas.
QUANTITY_EPSILON = 1e-9


class SimulationEngine:

    def __init__(
        self,
        database_path="memory/invest.db",
        initial_balance=1000.0,
        account_name="default",
        fee_rate=0.001,
        slippage_rate=0.0005,
        max_exposure_pct=MAX_EXPOSURE_PERCENT,
        portfolio_limits=None,
        portfolio_metadata_by_symbol=None,
    ):
        self.database_path = str(database_path)
        self.account_name = str(account_name).strip()

        self.initial_balance = self._number(
            initial_balance, "initial_balance"
        )
        self.fee_rate = self._number(fee_rate, "fee_rate")
        self.slippage_rate = self._number(
            slippage_rate, "slippage_rate"
        )
        self.max_exposure_pct = self._number(
            max_exposure_pct, "max_exposure_pct"
        )

        if not self.account_name:
            raise ValueError("Nome da conta invalido.")
        if self.initial_balance <= 0:
            raise ValueError("Capital inicial deve ser positivo.")
        if not 0 <= self.fee_rate < 1:
            raise ValueError("Taxa invalida.")
        if not 0 <= self.slippage_rate < 1:
            raise ValueError("Slippage invalido.")
        if not 0 < self.max_exposure_pct <= 100:
            raise ValueError("Limite de exposicao invalido.")

        Path(self.database_path).parent.mkdir(
            parents=True, exist_ok=True
        )
        self._initialize()
        self.account_id = self._get_or_create_account()

        # RISK GATE: toda abertura exige autorizacao validada por este
        # RiskManager (mesma instancia, mesma chave de assinatura).
        self._risk_manager = RiskManager(
            capital=self.initial_balance,
            simulation_engine=self,
        )
        self._portfolio_risk_manager = None
        self._portfolio_risk_metadata = {}
        self._configure_portfolio_risk(
            portfolio_limits, portfolio_metadata_by_symbol
        )

    @staticmethod
    def _portfolio_limits_payload(limits):
        if not isinstance(limits, PortfolioLimits):
            raise ValueError("portfolio_limits deve ser PortfolioLimits")
        return {
            "max_open_positions": limits.max_open_positions,
            "max_concentration_percent": limits.max_concentration_percent,
            "max_open_risk_percent": limits.max_open_risk_percent,
            "max_by_asset_class_percent": dict(limits.max_by_asset_class_percent),
            "max_by_sector_percent": dict(limits.max_by_sector_percent),
            "max_by_currency_percent": dict(limits.max_by_currency_percent),
            "max_by_factor_percent": dict(limits.max_by_factor_percent),
        }

    @staticmethod
    def _normalize_portfolio_metadata(metadata):
        if not isinstance(metadata, Mapping):
            raise ValueError("portfolio_metadata_by_symbol deve ser um mapeamento")
        normalized = {}
        for raw_symbol, raw_data in metadata.items():
            if not isinstance(raw_symbol, str) or not raw_symbol.strip():
                raise ValueError("simbolo invalido em portfolio_metadata_by_symbol")
            symbol = raw_symbol.strip().upper()
            if symbol in normalized:
                raise ValueError(f"metadado duplicado para {symbol}")
            if not isinstance(raw_data, Mapping):
                raise ValueError(f"metadado de {symbol} deve ser um mapeamento")
            item = {}
            for key, value in raw_data.items():
                if not isinstance(key, str) or not key.strip():
                    raise ValueError(f"campo de metadado invalido para {symbol}")
                key = key.strip()
                if key == "factors":
                    if not isinstance(value, Mapping):
                        raise ValueError(f"factors de {symbol} deve ser um mapeamento")
                    factors = {}
                    for factor, loading in value.items():
                        if not isinstance(factor, str) or not factor.strip():
                            raise ValueError(f"fator invalido para {symbol}")
                        number = SimulationEngine._number(
                            loading, f"factor {symbol}/{factor}"
                        )
                        factors[factor.strip().upper()] = number
                    item[key] = factors
                elif isinstance(value, str):
                    if not value.strip():
                        raise ValueError(f"metadado vazio: {symbol}/{key}")
                    item[key] = value.strip().upper()
                else:
                    raise ValueError(f"metadado nao suportado: {symbol}/{key}")
            normalized[symbol] = item
        # Rejeita tipos e valores JSON nao deterministas antes de persistir.
        json.dumps(normalized, sort_keys=True, allow_nan=False)
        return normalized

    def _configure_portfolio_risk(self, limits, metadata):
        supplied = limits is not None or metadata is not None
        if metadata is not None and limits is None:
            raise ValueError(
                "portfolio_metadata_by_symbol exige portfolio_limits"
            )
        if limits is not None:
            limits_payload = self._portfolio_limits_payload(limits)
            metadata_payload = self._normalize_portfolio_metadata(
                {} if metadata is None else metadata
            )
            requested = {
                "limits": limits_payload,
                "metadata": metadata_payload,
            }
        else:
            requested = None

        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM sim_portfolio_risk_policy WHERE account_id=?",
                (self.account_id,),
            ).fetchone()
            if row is None and supplied:
                canonical = json.dumps(requested, sort_keys=True, separators=(",", ":"), allow_nan=False)
                import hashlib
                digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                db.execute(
                    "INSERT INTO sim_portfolio_risk_policy "
                    "(account_id,limits_json,metadata_json,config_hash,created_at) "
                    "VALUES (?,?,?,?,?)",
                    (
                        self.account_id,
                        json.dumps(limits_payload, sort_keys=True, separators=(",", ":"), allow_nan=False),
                        json.dumps(metadata_payload, sort_keys=True, separators=(",", ":"), allow_nan=False),
                        digest,
                        self._now(),
                    ),
                )
                persisted = requested
            elif row is not None:
                persisted = {
                    "limits": json.loads(row["limits_json"]),
                    "metadata": json.loads(row["metadata_json"]),
                }
                canonical = json.dumps(persisted, sort_keys=True, separators=(",", ":"), allow_nan=False)
                import hashlib
                persisted_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                if persisted_hash != row["config_hash"]:
                    raise SimulationError("Hash da politica de risco de portfolio nao confere.")
                if supplied and requested != persisted:
                    raise SimulationError(
                        "Politica de risco de portfolio diverge da politica persistida; "
                        "alteracao exige migracao explicita."
                    )
            else:
                persisted = None

        if persisted is not None:
            self._portfolio_risk_manager = PortfolioRiskManager(
                PortfolioLimits(**persisted["limits"])
            )
            self._portfolio_risk_metadata = persisted["metadata"]

    @property
    def portfolio_risk_enabled(self):
        return self._portfolio_risk_manager is not None


    def get_portfolio_risk_snapshot(self):
        """Retorna snapshot consistente somente-leitura para avaliacao consultiva.

        Posicoes, equity e politica sao lidas na mesma transacao SQLite. O
        snapshot nao e uma autorizacao e pode ficar obsoleto imediatamente;
        `open_position` reavalia os limites no proprio BEGIN IMMEDIATE.
        """
        snapshot_at = self._now()
        with self._connect() as db:
            db.execute("BEGIN")
            account = db.execute(
                "SELECT * FROM sim_accounts WHERE id=?", (self.account_id,)
            ).fetchone()
            if account is None:
                raise SimulationError("Conta nao encontrada para snapshot de risco.")
            rows = db.execute(
                "SELECT * FROM sim_positions WHERE account_id=? AND status='OPEN' ORDER BY id",
                (self.account_id,),
            ).fetchall()
            policy_row = db.execute(
                "SELECT * FROM sim_portfolio_risk_policy WHERE account_id=?",
                (self.account_id,),
            ).fetchone()
            positions = [dict(row) for row in rows]
            exposure = sum(float(row["entry_notional"]) for row in rows)
            policy = None
            if policy_row is not None:
                policy = {
                    "limits": json.loads(policy_row["limits_json"]),
                    "metadata": json.loads(policy_row["metadata_json"]),
                    "config_hash": policy_row["config_hash"],
                }
        return {
            "schema_version": "1.0",
            "account_id": str(self.account_id),
            "account_name": self.account_name,
            "snapshot_at": snapshot_at,
            "equity": float(account["cash_balance"]) + exposure,
            "cash_balance": float(account["cash_balance"]),
            "open_exposure": exposure,
            "open_positions": positions,
            "portfolio_policy": policy,
            "execution": "DISABLED",
        }

    @property
    def risk_manager(self):
        """RiskManager dono do gate de abertura desta conta."""
        return self._risk_manager

    @staticmethod
    def _number(value, name):
        if isinstance(value, bool):
            raise ValueError(f"{name} deve ser numerico.")

        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"{name} deve ser numerico.")

        if not isfinite(number):
            raise ValueError(f"{name} deve ser finito.")

        return number

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def _initialize(self):
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sim_accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    initial_balance REAL NOT NULL,
                    cash_balance REAL NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sim_positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    asset TEXT NOT NULL,
                    side TEXT NOT NULL CHECK(side IN ('LONG','SHORT')),
                    quantity REAL NOT NULL,
                    entry_price REAL NOT NULL,
                    entry_notional REAL NOT NULL,
                    entry_fee REAL NOT NULL,
                    opened_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    closed_at TEXT,
                    exit_price REAL,
                    gross_pnl REAL,
                    net_pnl REAL,
                    stop_price REAL,
                    FOREIGN KEY(account_id)
                        REFERENCES sim_accounts(id)
                );

                CREATE TABLE IF NOT EXISTS sim_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    position_id INTEGER NOT NULL,
                    action TEXT NOT NULL,
                    asset TEXT NOT NULL,
                    side TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    execution_price REAL NOT NULL,
                    fee REAL NOT NULL,
                    gross_pnl REAL NOT NULL DEFAULT 0,
                    net_pnl REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(account_id)
                        REFERENCES sim_accounts(id),
                    FOREIGN KEY(position_id)
                        REFERENCES sim_positions(id)
                );

                CREATE INDEX IF NOT EXISTS idx_sim_positions_open
                ON sim_positions(account_id, status);

                CREATE INDEX IF NOT EXISTS idx_sim_events_account
                ON sim_events(account_id, created_at);
            """)

            position_columns = {
                row["name"]
                for row in db.execute(
                    "PRAGMA table_info(sim_positions)"
                ).fetchall()
            }

            if "stop_price" not in position_columns:
                db.execute(
                    "ALTER TABLE sim_positions "
                    "ADD COLUMN stop_price REAL"
                )

            db.execute("""
                CREATE TABLE IF NOT EXISTS sim_equity_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    equity REAL NOT NULL,
                    cash_balance REAL NOT NULL,
                    reserved_exposure REAL NOT NULL,
                    realized_net_pnl REAL NOT NULL,
                    unrealized_net_pnl REAL NOT NULL,
                    open_positions INTEGER NOT NULL,
                    peak_equity REAL NOT NULL,
                    drawdown_amount REAL NOT NULL,
                    drawdown_pct REAL NOT NULL,
                    FOREIGN KEY(account_id)
                        REFERENCES sim_accounts(id)
                )
            """)

            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_sim_equity_account
                ON sim_equity_snapshots(account_id, created_at, id)
            """)

            # Uso unico de autorizacoes (Risk Gate). Tabela sidecar nova,
            # criada pelo mesmo mecanismo idempotente existente; nenhum
            # dado ou tabela anterior e alterado (sem migracao).
            db.execute("""
                CREATE TABLE IF NOT EXISTS sim_authorization_usage (
                    nonce TEXT PRIMARY KEY,
                    account_id INTEGER NOT NULL,
                    used_at TEXT NOT NULL,
                    FOREIGN KEY(account_id)
                        REFERENCES sim_accounts(id)
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS sim_portfolio_risk_policy (
                    account_id INTEGER PRIMARY KEY,
                    limits_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    config_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(account_id) REFERENCES sim_accounts(id)
                )
            """)

    def _get_or_create_account(self):
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM sim_accounts WHERE name = ?",
                (self.account_name,)
            ).fetchone()

            if row:
                if abs(
                    row["initial_balance"] - self.initial_balance
                ) > 0.00000001:
                    raise SimulationError(
                        "A conta ja existe com outro capital inicial. "
                        "Use o capital original ou outro nome de conta."
                    )
                return row["id"]

            cursor = db.execute("""
                INSERT INTO sim_accounts
                (name, initial_balance, cash_balance, created_at)
                VALUES (?, ?, ?, ?)
            """, (
                self.account_name,
                self.initial_balance,
                self.initial_balance,
                self._now(),
            ))
            return cursor.lastrowid

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    def _authorize_open(
        self,
        asset,
        side,
        quantity,
        market_price,
        stop_price,
        authorization,
        db,
    ):
        """RISK GATE do SimulationEngine (fail-closed).

        Barreira na fronteira de abertura: exige RiskManager ativo,
        autorizacao assinada (HMAC), correspondencia exata com a
        operacao, nonce nao utilizado e REVALIDACAO do risco com o
        estado atual da conta (saldo, exposicao e PnL diario).
        """
        risk_manager = self._risk_manager

        if risk_manager is None:
            raise RiskAuthorizationError(
                "RiskManager nao configurado: abertura bloqueada."
            )

        if authorization is None:
            raise RiskAuthorizationError(
                "Autorizacao do RiskManager obrigatoria."
            )

        if not isinstance(authorization, RiskAuthorization):
            raise RiskAuthorizationError(
                "Autorizacao invalida: tipo nao reconhecido."
            )

        # A verificacao publica executa validacao estrutural + HMAC.
        # Somente depois da assinatura valida comparamos a conta-alvo.
        try:
            risk_manager.verify_authorization(authorization)
        except RiskBlockedError as error:
            raise RiskAuthorizationError(
                f"Autorizacao invalida: {error}"
            ) from error

        if authorization.account_name != self.account_name:
            raise RiskAuthorizationError(
                "Autorizacao emitida para outra conta."
            )

        if authorization.asset != asset:
            raise RiskAuthorizationError(
                "Autorizacao nao corresponde ao ativo."
            )

        if authorization.side != side:
            raise RiskAuthorizationError(
                "Autorizacao nao corresponde ao lado."
            )

        if stop_price is None:
            raise RiskAuthorizationError(
                "Stop valido e obrigatorio para abrir posicao."
            )

        if authorization.stop != stop_price:
            raise RiskAuthorizationError(
                "Autorizacao nao corresponde ao stop."
            )

        if (
            abs(market_price - authorization.entry_ref)
            > authorization.entry_ref * AUTHORIZATION_PRICE_TOLERANCE
        ):
            raise RiskAuthorizationError(
                "Preco fora da tolerancia autorizada."
            )

        if quantity > authorization.quantity_approved + QUANTITY_EPSILON:
            raise RiskAuthorizationError(
                "Quantidade excede a quantidade aprovada."
            )

        already_used = db.execute(
            "SELECT 1 FROM sim_authorization_usage WHERE nonce = ?",
            (authorization.nonce,),
        ).fetchone()
        if already_used:
            raise RiskAuthorizationError("Autorizacao ja utilizada.")

        if (
            authorization.fee_rate != self.fee_rate
            or authorization.slippage_rate != self.slippage_rate
            or authorization.trade_risk_pct != risk_manager.trade_risk_pct
            or authorization.daily_loss_pct != risk_manager.daily_loss_pct
            or authorization.max_exposure_pct
            != risk_manager.max_exposure_pct
            or authorization.capital != risk_manager.capital
        ):
            raise RiskAuthorizationError(
                "Parametros de risco/custos mudaram desde a emissao."
            )

        # Revalidacao com o estado ATUAL: saldo, exposicao e PnL diario.
        try:
            assessment = risk_manager.evaluate(
                entry=market_price,
                stop=stop_price,
                side=side,
            )
        except ValueError as error:
            raise RiskAuthorizationError(
                f"Revalidacao de risco falhou: {error}"
            ) from error

        if assessment.get("status") != "APROVADO_PARA_SIMULACAO":
            raise RiskAuthorizationError(
                "Revalidacao de risco bloqueou a abertura: "
                f"{assessment.get('reason')}"
            )

        if quantity > (
            float(assessment["quantidade_calculada"]) + QUANTITY_EPSILON
        ):
            raise RiskAuthorizationError(
                "Quantidade excede o limite aprovado na revalidacao."
            )

    def open_position(
        self,
        asset,
        side,
        quantity,
        market_price,
        stop_price=None,
        authorization=None,
    ):
        asset = str(asset).strip().upper()
        side = str(side).strip().upper()
        quantity = self._number(quantity, "quantity")
        market_price = self._number(market_price, "market_price")

        if not asset:
            raise ValueError("Ativo obrigatorio.")
        if side not in ("LONG", "SHORT"):
            raise ValueError("Lado deve ser LONG ou SHORT.")
        if quantity <= 0 or market_price <= 0:
            raise ValueError("Quantidade e preco devem ser positivos.")

        if stop_price is not None:
            stop_price = self._number(stop_price, "stop_price")
            if stop_price <= 0:
                raise ValueError("Stop deve ser positivo.")

        # Slippage adverso na abertura.
        factor = (
            1 + self.slippage_rate
            if side == "LONG"
            else 1 - self.slippage_rate
        )
        execution_price = market_price * factor
        if not isfinite(execution_price) or execution_price <= 0:
            raise ValueError("Preco de execucao excede faixa numerica.")

        if stop_price is not None:
            if side == "LONG" and stop_price >= execution_price:
                raise ValueError(
                    "Stop LONG deve ficar abaixo da entrada."
                )
            if side == "SHORT" and stop_price <= execution_price:
                raise ValueError(
                    "Stop SHORT deve ficar acima da entrada."
                )

        notional = quantity * execution_price
        fee = notional * self.fee_rate
        if not isfinite(notional) or notional <= 0 or not isfinite(fee):
            raise ValueError("Notional/taxa excede faixa numerica.")

        # Serializa aberturas concorrentes ANTES da revalidacao de risco.
        # O lock permanece ate nonce, caixa, posicao e evento serem gravados.
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")

            self._authorize_open(
                asset=asset,
                side=side,
                quantity=quantity,
                market_price=market_price,
                stop_price=stop_price,
                authorization=authorization,
                db=db,
            )

            # Uso unico confirmado dentro da mesma transacao: ou a
            # posicao inteira e gravada, ou nada (inclusive o nonce).
            used = db.execute(
                "SELECT 1 FROM sim_authorization_usage "
                "WHERE nonce = ?",
                (authorization.nonce,),
            ).fetchone()

            if used:
                raise SimulationError("Autorizacao ja utilizada.")

            db.execute(
                """
                INSERT INTO sim_authorization_usage
                (nonce, account_id, used_at)
                VALUES (?, ?, ?)
                """,
                (
                    authorization.nonce,
                    self.account_id,
                    self._now(),
                ),
            )

            account = db.execute(
                "SELECT * FROM sim_accounts WHERE id = ?",
                (self.account_id,)
            ).fetchone()

            open_rows = db.execute("""
                SELECT * FROM sim_positions
                WHERE account_id = ? AND status = 'OPEN'
                ORDER BY id
            """, (self.account_id,)).fetchall()
            open_positions = [dict(row) for row in open_rows]
            exposure = sum(float(row["entry_notional"]) for row in open_rows)

            if self._portfolio_risk_manager is not None:
                portfolio_equity = float(account["cash_balance"]) + exposure
                pending_risk = (
                    abs(execution_price - stop_price) * quantity
                    if stop_price is not None else 0.0
                )
                try:
                    portfolio_report = self._portfolio_risk_manager.check_snapshot(
                        open_positions,
                        portfolio_equity,
                        pending_opens=1,
                        pending_notional=notional,
                        pending_symbol=asset,
                        pending_risk=pending_risk,
                        metadata_by_symbol=self._portfolio_risk_metadata,
                        account_id=str(self.account_id),
                    )
                    portfolio_report.raise_if_violated()
                except (RiskBlockedError, ValueError) as error:
                    raise RiskAuthorizationError(
                        f"Risk Gate de portfolio bloqueou a abertura: {error}"
                    ) from error

            exposure_limit = (
                account["initial_balance"]
                * self.max_exposure_pct / 100
            )

            if exposure + notional > exposure_limit + 1e-8:
                raise SimulationError(
                    "Limite de exposicao da conta excedido."
                )

            required_cash = notional + fee
            if account["cash_balance"] + 1e-8 < required_cash:
                raise SimulationError("Saldo virtual insuficiente.")

            db.execute("""
                UPDATE sim_accounts
                SET cash_balance = cash_balance - ?
                WHERE id = ?
            """, (required_cash, self.account_id))

            cursor = db.execute("""
                INSERT INTO sim_positions (
                    account_id, asset, side, quantity,
                    entry_price, entry_notional, entry_fee,
                    opened_at, status, stop_price
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)
            """, (
                self.account_id, asset, side, quantity,
                execution_price, notional, fee, self._now(),
                stop_price
            ))

            position_id = cursor.lastrowid

            db.execute("""
                INSERT INTO sim_events (
                    account_id, position_id, action, asset,
                    side, quantity, execution_price, fee,
                    created_at
                ) VALUES (?, ?, 'OPEN', ?, ?, ?, ?, ?, ?)
            """, (
                self.account_id, position_id, asset, side,
                quantity, execution_price, fee, self._now()
            ))

        return self.get_position(position_id)

    def set_position_stop(self, position_id, stop_price):
        stop_price = self._number(stop_price, "stop_price")
        if stop_price <= 0:
            raise ValueError("Stop deve ser positivo.")

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")

            position = db.execute("""
                SELECT * FROM sim_positions
                WHERE id = ? AND account_id = ?
            """, (position_id, self.account_id)).fetchone()

            if not position or position["status"] != "OPEN":
                raise SimulationError(
                    "Posicao inexistente ou ja encerrada."
                )

            previous_stop = position["stop_price"]
            if position["side"] == "LONG":
                if stop_price >= position["entry_price"]:
                    raise ValueError(
                        "Stop LONG deve ficar abaixo da entrada."
                    )
                if previous_stop is not None and stop_price < previous_stop:
                    raise SimulationError(
                        "Stop LONG nao pode ser afrouxado; somente apertado."
                    )
            else:
                if stop_price <= position["entry_price"]:
                    raise ValueError(
                        "Stop SHORT deve ficar acima da entrada."
                    )
                if previous_stop is not None and stop_price > previous_stop:
                    raise SimulationError(
                        "Stop SHORT nao pode ser afrouxado; somente apertado."
                    )

            db.execute("""
                UPDATE sim_positions
                SET stop_price = ?
                WHERE id = ? AND account_id = ? AND status = 'OPEN'
            """, (stop_price, position_id, self.account_id))

        return self.get_position(position_id)

    def monitor_stops(self, market_prices):
        """Verifica stops usando os preços de mercado fornecidos.

        O fechamento ocorre pelo preço recebido, não pelo preço do stop.
        Isso representa o risco de gaps e aplica o slippage já configurado.
        """
        from collections.abc import Mapping

        if not isinstance(market_prices, Mapping):
            raise ValueError("market_prices deve ser um mapeamento.")

        prices = {}
        for asset, value in market_prices.items():
            if not isinstance(asset, str) or not asset.strip():
                raise ValueError("Nome de ativo invalido.")

            key = asset.strip().upper()
            if key in prices:
                raise ValueError(f"Ativo duplicado: {key}")

            price = self._number(value, f"preco de {key}")
            if price <= 0:
                raise ValueError(f"Preco de {key} deve ser positivo.")

            prices[key] = price

        with self._connect() as db:
            rows = db.execute("""
                SELECT * FROM sim_positions
                WHERE account_id = ? AND status = 'OPEN'
                ORDER BY id
            """, (self.account_id,)).fetchall()

        checked = 0
        closed = []
        unprotected = []
        missing_prices = []

        for row in rows:
            position = dict(row)
            position_id = position["id"]
            asset = position["asset"].upper()
            stop = position["stop_price"]

            if stop is None:
                unprotected.append(position_id)
                continue

            if asset not in prices:
                missing_prices.append(asset)
                continue

            market_price = prices[asset]
            checked += 1

            triggered = (
                market_price <= stop
                if position["side"] == "LONG"
                else market_price >= stop
            )

            if triggered:
                result = self.close_position(
                    position_id,
                    market_price,
                )
                closed.append({
                    "position_id": position_id,
                    "asset": asset,
                    "side": position["side"],
                    "stop_price": stop,
                    "market_price": market_price,
                    "position": result,
                })

        return {
            "checked": checked,
            "closed": closed,
            "closed_count": len(closed),
            "unprotected": unprotected,
            "missing_prices": sorted(set(missing_prices)),
            "execution": "DISABLED",
        }

    def close_position(self, position_id, market_price):
        market_price = self._number(market_price, "market_price")
        if market_price <= 0:
            raise ValueError("Preco deve ser positivo.")

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")

            position = db.execute("""
                SELECT * FROM sim_positions
                WHERE id = ? AND account_id = ?
            """, (position_id, self.account_id)).fetchone()

            if not position or position["status"] != "OPEN":
                raise SimulationError(
                    "Posicao inexistente ou ja encerrada."
                )

            side = position["side"]

            # Slippage adverso no fechamento.
            factor = (
                1 - self.slippage_rate
                if side == "LONG"
                else 1 + self.slippage_rate
            )
            execution_price = market_price * factor
            if not isfinite(execution_price) or execution_price <= 0:
                raise ValueError("Preco de saida excede faixa numerica.")

            quantity = position["quantity"]
            exit_notional = quantity * execution_price
            exit_fee = exit_notional * self.fee_rate
            if not isfinite(exit_notional) or not isfinite(exit_fee):
                raise ValueError("Notional/taxa de saida excede faixa numerica.")

            if side == "LONG":
                gross_pnl = (
                    execution_price - position["entry_price"]
                ) * quantity
            else:
                gross_pnl = (
                    position["entry_price"] - execution_price
                ) * quantity

            net_pnl = (
                gross_pnl - position["entry_fee"] - exit_fee
            )

            # Libera o valor reservado e contabiliza o resultado.
            released_cash = (
                position["entry_notional"]
                + gross_pnl
                - exit_fee
            )
            if not all(isfinite(value) for value in (
                gross_pnl, net_pnl, released_cash
            )):
                raise ValueError("PnL/caixa de saida excede faixa numerica.")

            db.execute("""
                UPDATE sim_accounts
                SET cash_balance = cash_balance + ?
                WHERE id = ?
            """, (released_cash, self.account_id))

            db.execute("""
                UPDATE sim_positions
                SET status = 'CLOSED',
                    closed_at = ?,
                    exit_price = ?,
                    gross_pnl = ?,
                    net_pnl = ?
                WHERE id = ? AND status = 'OPEN'
            """, (
                self._now(), execution_price,
                gross_pnl, net_pnl, position_id
            ))

            db.execute("""
                INSERT INTO sim_events (
                    account_id, position_id, action, asset,
                    side, quantity, execution_price, fee,
                    gross_pnl, net_pnl, created_at
                ) VALUES (?, ?, 'CLOSE', ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                self.account_id, position_id,
                position["asset"], side, quantity,
                execution_price, exit_fee, gross_pnl,
                net_pnl, self._now()
            ))

        return self.get_position(position_id)

    def get_position(self, position_id):
        with self._connect() as db:
            row = db.execute("""
                SELECT * FROM sim_positions
                WHERE id = ? AND account_id = ?
            """, (position_id, self.account_id)).fetchone()

            return dict(row) if row else None

    def list_open_positions(self):
        with self._connect() as db:
            rows = db.execute("""
                SELECT * FROM sim_positions
                WHERE account_id = ? AND status = 'OPEN'
                ORDER BY id
            """, (self.account_id,)).fetchall()

            return [dict(row) for row in rows]


    def audit_state(self, *, tolerance: float = 1e-6):
        """Auditoria somente-leitura de consistencia do estado simulado.

        Verifica caixa reconciliado, exposicao reservada, eventos por posicao,
        uso de autorizacoes, integridade SQLite e chaves estrangeiras.
        Nao corrige nem altera registros.
        """
        tolerance = self._number(tolerance, "tolerance")
        if tolerance < 0:
            raise ValueError("tolerance deve ser >= 0")
        violations = []
        with self._connect() as db:
            account = db.execute(
                "SELECT * FROM sim_accounts WHERE id=?", (self.account_id,)
            ).fetchone()
            positions = db.execute(
                "SELECT * FROM sim_positions WHERE account_id=? ORDER BY id",
                (self.account_id,),
            ).fetchall()
            events = db.execute(
                "SELECT * FROM sim_events WHERE account_id=? ORDER BY id",
                (self.account_id,),
            ).fetchall()
            usage_count = db.execute(
                "SELECT COUNT(*) FROM sim_authorization_usage WHERE account_id=?",
                (self.account_id,),
            ).fetchone()[0]
            integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
            foreign_key_errors = db.execute("PRAGMA foreign_key_check").fetchall()

        if integrity != "ok":
            violations.append(f"SQLITE_INTEGRITY:{integrity}")
        if foreign_key_errors:
            violations.append(f"FOREIGN_KEY_ERRORS:{len(foreign_key_errors)}")

        open_positions = [row for row in positions if row["status"] == "OPEN"]
        closed_positions = [row for row in positions if row["status"] == "CLOSED"]
        unknown_statuses = [row["id"] for row in positions if row["status"] not in ("OPEN", "CLOSED")]
        if unknown_statuses:
            violations.append(f"UNKNOWN_POSITION_STATUS:{unknown_statuses}")

        expected_cash = float(account["initial_balance"])
        closed_net = sum(float(row["net_pnl"] or 0.0) for row in closed_positions)
        open_reserved = sum(
            float(row["entry_notional"]) + float(row["entry_fee"])
            for row in open_positions
        )
        expected_cash += closed_net - open_reserved
        actual_cash = float(account["cash_balance"])
        if abs(actual_cash - expected_cash) > tolerance:
            violations.append(
                f"CASH_RECONCILIATION:{actual_cash:.12f}!={expected_cash:.12f}"
            )

        reserved_notional = sum(float(row["entry_notional"]) for row in open_positions)
        open_event_count = sum(1 for row in events if row["action"] == "OPEN")
        if usage_count > open_event_count:
            violations.append(
                f"AUTHORIZATION_USAGE_EXCEEDS_OPEN_EVENTS:{usage_count}>{open_event_count}"
            )

        by_position = {}
        for event in events:
            by_position.setdefault(event["position_id"], []).append(event)
        for position in positions:
            related = by_position.get(position["id"], [])
            open_count = sum(1 for event in related if event["action"] == "OPEN")
            close_count = sum(1 for event in related if event["action"] == "CLOSE")
            if open_count != 1:
                violations.append(f"POSITION_{position['id']}_OPEN_EVENTS:{open_count}")
            expected_close_count = 1 if position["status"] == "CLOSED" else 0
            if close_count != expected_close_count:
                violations.append(
                    f"POSITION_{position['id']}_CLOSE_EVENTS:{close_count}!={expected_close_count}"
                )
            if len(related) != open_count + close_count:
                violations.append(f"POSITION_{position['id']}_UNKNOWN_EVENTS")

        return {
            "ok": not violations,
            "violations": tuple(violations),
            "account_id": self.account_id,
            "position_count": len(positions),
            "open_positions": len(open_positions),
            "closed_positions": len(closed_positions),
            "event_count": len(events),
            "authorization_usage_count": int(usage_count),
            "cash_balance": actual_cash,
            "expected_cash_balance": expected_cash,
            "reserved_exposure": reserved_notional,
            "integrity_check": integrity,
            "foreign_key_errors": len(foreign_key_errors),
            "read_only": True,
            "execution": "DISABLED",
        }

    def get_account_valuation(self, market_prices):
        """Calcula o patrimonio estimado de liquidacao das posicoes."""
        from collections.abc import Mapping

        if not isinstance(market_prices, Mapping):
            raise ValueError("market_prices deve ser um mapeamento.")

        prices = {}

        for asset, price in market_prices.items():
            if not isinstance(asset, str) or not asset.strip():
                raise ValueError("Nome de ativo invalido.")

            key = asset.strip().upper()

            if key in prices:
                raise ValueError(f"Ativo duplicado: {key}")

            value = self._number(price, f"preco de {key}")
            if value <= 0:
                raise ValueError(f"Preco de {key} deve ser positivo.")

            prices[key] = value

        with self._connect() as db:
            account = db.execute(
                "SELECT * FROM sim_accounts WHERE id = ?",
                (self.account_id,)
            ).fetchone()

            positions = db.execute("""
                SELECT * FROM sim_positions
                WHERE account_id = ? AND status = 'OPEN'
                ORDER BY id
            """, (self.account_id,)).fetchall()

            realized = db.execute("""
                SELECT
                    COALESCE(SUM(net_pnl), 0),
                    COALESCE(SUM(gross_pnl), 0),
                    COUNT(*)
                FROM sim_positions
                WHERE account_id = ? AND status = 'CLOSED'
            """, (self.account_id,)).fetchone()

            missing = sorted({
                row["asset"].upper()
                for row in positions
                if row["asset"].upper() not in prices
            })

            if missing:
                raise SimulationError(
                    "Precos ausentes para posicoes abertas: "
                    + ", ".join(missing)
                )

            cash = float(account["cash_balance"])
            reserved = 0.0
            gross_total = 0.0
            exit_fees = 0.0
            net_total = 0.0
            details = []

            for row in positions:
                asset = row["asset"].upper()
                side = row["side"]
                quantity = float(row["quantity"])
                entry_price = float(row["entry_price"])
                entry_notional = float(row["entry_notional"])
                entry_fee = float(row["entry_fee"])
                mark_price = prices[asset]

                factor = (
                    1 - self.slippage_rate
                    if side == "LONG"
                    else 1 + self.slippage_rate
                )

                exit_price = mark_price * factor
                exit_notional = quantity * exit_price
                exit_fee = exit_notional * self.fee_rate

                if side == "LONG":
                    gross = (exit_price - entry_price) * quantity
                else:
                    gross = (entry_price - exit_price) * quantity

                net = gross - entry_fee - exit_fee

                reserved += entry_notional
                gross_total += gross
                exit_fees += exit_fee
                net_total += net

                details.append({
                    "position_id": row["id"],
                    "asset": asset,
                    "side": side,
                    "quantity": quantity,
                    "entry_price": entry_price,
                    "mark_price": mark_price,
                    "hypothetical_exit_price": exit_price,
                    "entry_fee": entry_fee,
                    "estimated_exit_fee": exit_fee,
                    "unrealized_gross_pnl": gross,
                    "unrealized_net_pnl": net,
                })

            realized_net = float(realized[0])
            realized_gross = float(realized[1])

            # A taxa de entrada ja foi descontada do caixa na abertura.
            equity = cash + reserved + gross_total - exit_fees

            reconciliation = (
                float(account["initial_balance"])
                + realized_net
                + net_total
            )

            return {
                "name": account["name"],
                "initial_balance": float(account["initial_balance"]),
                "cash_balance": cash,
                "reserved_exposure": reserved,
                "realized_net_pnl": realized_net,
                "realized_gross_pnl": realized_gross,
                "unrealized_gross_pnl": gross_total,
                "unrealized_net_pnl": net_total,
                "estimated_exit_fees": exit_fees,
                "equity": equity,
                "equity_reconciliation": reconciliation,
                "reconciliation_difference": equity - reconciliation,
                "open_positions": len(positions),
                "closed_positions": int(realized[2]),
                "positions": details,
                "execution": "DISABLED",
            }

    def record_equity_snapshot(self, market_prices):
        valuation = self.get_account_valuation(market_prices)

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")

            previous_peak = db.execute("""
                SELECT MAX(peak_equity)
                FROM sim_equity_snapshots
                WHERE account_id = ?
            """, (self.account_id,)).fetchone()[0]

            peak = max(
                self.initial_balance,
                float(previous_peak or self.initial_balance),
                valuation["equity"],
            )

            drawdown_amount = max(0.0, peak - valuation["equity"])
            drawdown_pct = (
                drawdown_amount / peak * 100
                if peak > 0 else 0.0
            )

            created_at = self._now()

            cursor = db.execute("""
                INSERT INTO sim_equity_snapshots (
                    account_id,
                    created_at,
                    equity,
                    cash_balance,
                    reserved_exposure,
                    realized_net_pnl,
                    unrealized_net_pnl,
                    open_positions,
                    peak_equity,
                    drawdown_amount,
                    drawdown_pct
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                self.account_id,
                created_at,
                valuation["equity"],
                valuation["cash_balance"],
                valuation["reserved_exposure"],
                valuation["realized_net_pnl"],
                valuation["unrealized_net_pnl"],
                valuation["open_positions"],
                peak,
                drawdown_amount,
                drawdown_pct,
            ))

            row = db.execute("""
                SELECT * FROM sim_equity_snapshots
                WHERE id = ?
            """, (cursor.lastrowid,)).fetchone()

            return dict(row)

    def get_drawdown(self):
        with self._connect() as db:
            account = db.execute("""
                SELECT name, initial_balance
                FROM sim_accounts
                WHERE id = ?
            """, (self.account_id,)).fetchone()

            row = db.execute("""
                SELECT *
                FROM sim_equity_snapshots
                WHERE account_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
            """, (self.account_id,)).fetchone()

            if row is None:
                return {
                    "name": account["name"],
                    "current_equity": float(account["initial_balance"]),
                    "peak_equity": float(account["initial_balance"]),
                    "drawdown_amount": 0.0,
                    "drawdown_pct": 0.0,
                    "snapshot_exists": False,
                    "execution": "DISABLED",
                }

            return {
                "name": account["name"],
                "current_equity": float(row["equity"]),
                "peak_equity": float(row["peak_equity"]),
                "drawdown_amount": float(row["drawdown_amount"]),
                "drawdown_pct": float(row["drawdown_pct"]),
                "snapshot_id": row["id"],
                "created_at": row["created_at"],
                "snapshot_exists": True,
                "execution": "DISABLED",
            }

    def get_equity_history(self, limit=100):
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("limit deve ser um numero inteiro.")

        if not 1 <= limit <= 10000:
            raise ValueError("limit deve estar entre 1 e 10000.")

        with self._connect() as db:
            rows = db.execute("""
                SELECT *
                FROM sim_equity_snapshots
                WHERE account_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
            """, (self.account_id, limit)).fetchall()

            return [dict(row) for row in reversed(rows)]

    def get_daily_realized_pnl(self, now=None):
        """Retorna o PnL liquido realizado no dia UTC da conta."""
        if now is None:
            now = datetime.now(timezone.utc)

        if not isinstance(now, datetime):
            raise ValueError("now deve ser um datetime.")

        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("now deve possuir fuso horario.")

        utc_now = now.astimezone(timezone.utc)
        day_start = utc_now.replace(
            hour=0, minute=0, second=0, microsecond=0
        ).isoformat()

        with self._connect() as db:
            row = db.execute("""
                SELECT COALESCE(SUM(net_pnl), 0)
                FROM sim_positions
                WHERE account_id = ?
                  AND status = 'CLOSED'
                  AND closed_at >= ?
            """, (self.account_id, day_start)).fetchone()

            return float(row[0])

    def get_account(self):
        with self._connect() as db:
            account = db.execute("""
                SELECT * FROM sim_accounts WHERE id = ?
            """, (self.account_id,)).fetchone()

            positions = db.execute("""
                SELECT COALESCE(SUM(entry_notional), 0)
                FROM sim_positions
                WHERE account_id = ? AND status = 'OPEN'
            """, (self.account_id,)).fetchone()[0]

            return {
                "name": account["name"],
                "initial_balance": account["initial_balance"],
                "cash_balance": account["cash_balance"],
                "reserved_exposure": positions,
                "equity_without_unrealized_pnl": (
                    account["cash_balance"] + positions
                ),
                "open_positions": len(self.list_open_positions()),
                "execution": "DISABLED",
            }
