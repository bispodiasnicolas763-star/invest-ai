from pathlib import Path

path = Path("core/orchestrator/engine.py")
source = path.read_text()

def replace_once(old, new, label):
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(
            f"ABORTADO: {label}: encontrados {count} trechos; esperado 1."
        )
    source = source.replace(old, new, 1)
    print("OK:", label)


replace_once(
    "from core.database import initialize, connect\n",
    "from core.database import initialize, connect\n"
    "from config.settings import ATR_PERIOD, ATR_STOP_MULTIPLIER\n"
    "from core.intelligence.atr import AverageTrueRange\n",
    "imports ATR",
)

replace_once(
    "    def register_decision(self, asset, decision, analysis):\n",
    '''    def get_closed_candles(self, asset):
        now_ms = int(time.time() * 1000)
        interval_ms = self.interval_ms[self.interval]

        with connect() as db:
            rows = db.execute(
                """
                SELECT open, high, low, close, open_time
                FROM market_candles
                WHERE asset = ? AND interval = ?
                ORDER BY open_time DESC
                LIMIT ?
                """,
                (asset, self.interval, self.candle_limit),
            ).fetchall()

        closed_rows = [
            row for row in rows
            if int(row[4]) + interval_ms <= now_ms
        ]
        closed_rows.reverse()

        if len(closed_rows) < ATR_PERIOD + 1:
            raise ValueError(
                f"Dados insuficientes para ATR({ATR_PERIOD})."
            )

        candles = [
            {
                "open": float(row[0]),
                "high": float(row[1]),
                "low": float(row[2]),
                "close": float(row[3]),
            }
            for row in closed_rows
        ]

        last_open_time = closed_rows[-1][4]
        last_close_time = int(last_open_time) + interval_ms
        age_seconds = (now_ms - last_close_time) / 1000

        if age_seconds > self.max_candle_age_seconds:
            raise ValueError(
                f"Dados OHLC desatualizados: {age_seconds:.0f}s."
            )

        return candles, last_open_time, age_seconds

    def register_decision(self, asset, decision, analysis):
''',
    "metodo OHLC",
)

replace_once(
    "        prices, last_open_time, age = self.get_closed_prices(asset)\n",
    '''        prices, last_open_time, age = self.get_closed_prices(asset)
        candles, _, ohlc_age = self.get_closed_candles(asset)

        atr = AverageTrueRange.calculate(
            candles,
            period=ATR_PERIOD,
        )
''',
    "coleta e calculo ATR",
)

replace_once(
    '''        record_id = self.register_decision(
            asset,
            decision,
            {
                "market": market,
                "strategy": strategy,
            },
        )
''',
    '''        if decision["direcao"] == "COMPRA":
            stop_price = AverageTrueRange.stop_price(
                entry=market["preco"],
                side="LONG",
                atr=atr,
                multiplier=ATR_STOP_MULTIPLIER,
            )
            risk_status = "STOP_DEFINIDO_RISCO_NAO_AVALIADO"

        elif decision["direcao"] == "VENDA":
            stop_price = AverageTrueRange.stop_price(
                entry=market["preco"],
                side="SHORT",
                atr=atr,
                multiplier=ATR_STOP_MULTIPLIER,
            )
            risk_status = "STOP_DEFINIDO_RISCO_NAO_AVALIADO"

        else:
            stop_price = None
            risk_status = "NAO_APLICAVEL_SEM_DIRECAO"

        decision_record = {
            "market": market,
            "strategy": strategy,
            "atr": atr,
            "atr_period": ATR_PERIOD,
            "atr_stop_multiplier": ATR_STOP_MULTIPLIER,
            "stop_inicial": stop_price,
            "risk_status": risk_status,
            "execution": "DISABLED",
        }

        record_id = self.register_decision(
            asset,
            decision,
            decision_record,
        )
''',
    "calculo do stop e registro",
)

replace_once(
    '''            "analise": analysis,
            "risk_status": "NAO_AVALIADO_STOP_NAO_DEFINIDO",
            "execution": "DISABLED",
''',
    '''            "analise": analysis,
            "risk_status": analysis.get(
                "risk_status",
                "NAO_AVALIADO_STOP_NAO_DEFINIDO",
            ),
            "execution": "DISABLED",
''',
    "status no registro SQLite",
)

replace_once(
    '            "risk_status": "NAO_AVALIADO_STOP_NAO_DEFINIDO",',
    '            "risk_status": risk_status,',
    "status no relatorio",
)

replace_once(
    '            "volatilidade": market["volatilidade_percentual"],\n',
    '''            "volatilidade": market["volatilidade_percentual"],
            "atr": atr,
            "atr_period": ATR_PERIOD,
            "atr_stop_multiplier": ATR_STOP_MULTIPLIER,
            "stop_inicial": stop_price,
            "idade_ohlc_segundos": round(ohlc_age, 1),
''',
    "campos ATR no relatorio",
)

replace_once(
    '            print("RSI:", item["rsi"])\n',
    '''            print("RSI:", item["rsi"])
            print("ATR:", item["atr"])
            print("Stop inicial:", item["stop_inicial"])
''',
    "impressao ATR",
)

compile(source, str(path), "exec")

temporary = path.with_suffix(".py.new")
temporary.write_text(source)

compile(temporary.read_text(), str(temporary), "exec")
temporary.replace(path)

print("\\nSUCESSO: engine.py atualizado e compilado.")
