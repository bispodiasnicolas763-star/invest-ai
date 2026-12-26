# INVEST AI

Plataforma modular de pesquisa de mercado, engenharia de dados, análise quantitativa, gestão de risco e apoio consultivo. O estado entregue é **SIMULATION / advisory-only**: a aplicação não envia ordens a corretoras e não habilita negociação financeira real.

> **Aviso operacional:** backtests, dados históricos, regras e estimativas de risco não garantem resultados futuros. Resultados dependem da qualidade dos dados, das premissas de custos e do modelo de execução.

## Mapa da arquitetura

| Camada | Responsabilidade | Estado nesta entrega |
|---|---|---|
| `investai_core/` | Contratos, configuração, SQLite, migrações, logs, relógio e monitoramento | Implementada; testes locais |
| `investai_data/` | Providers públicos, CSV histórico, normalização OHLCV, qualidade e cache | Implementada; rede depende de disponibilidade externa |
| `investai_quant/` | Indicadores, estratégias, backtest LONG/SHORT, métricas, walk-forward e bootstrap histórico | Implementada para simulação spot simplificada |
| `investai_risk/` | Fachada do Risk Gate legado, pré-flight, exposição, sizing, auditoria e stress testing | Implementada; não substitui o gate legado |
| `investai_brain/` | Knowledge base, busca/RAG extrativa, evidências, memória, aprendizagem e advisor | Implementada como inteligência determinística consultiva; sem LLM integrado |
| `core/`, `simulation/`, `markets/` | Núcleo legado, motor de simulação e integrações existentes | Preservados e incluídos na suíte de regressão |

## Princípios de segurança

1. A execução financeira real permanece desativada. A configuração recusa modo diferente de `SIMULATION`.
2. O BRAIN produz sugestões, não ordens. O guardrail AST e a matriz de dependências isolam essa camada do motor e do Risk Gate.
3. Aberturas simuladas continuam passando pelo Risk Gate HMAC do núcleo legado, com revalidação transacional e nonce de uso único.
4. Limites de risco não são alterados por variáveis de ambiente nem por sugestões do BRAIN.
5. A camada de dados não inventa candles: registros inválidos são rejeitados com motivo.
6. Nenhuma credencial de corretora é necessária ou incluída nesta entrega.

## Requisitos

- Python 3.11 ou superior.
- Runtime: biblioteca padrão do Python; providers HTTP usam `urllib`.
- Desenvolvimento/testes: `pytest` e `pytest-cov`.

### Ambiente desktop

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

### Termux / Android

```bash
pkg update
pkg install python
cd ~/invest-ai
python -m pip install -r requirements-dev.txt
bash scripts/termux_validate.sh
```

O script realiza compilação e suíte completa. Para cobertura:

```bash
bash scripts/run_quality.sh --coverage
```

## Backup e restauração SQLite

Os bancos geridos por `investai_core.Database` podem gerar snapshots consistentes via API nativa do SQLite. O destino não é sobrescrito sem `overwrite=True`; backup e restauração validam `integrity_check` e `foreign_key_check` antes de publicar o arquivo.

```python
from investai_core import Database

source = Database("memory/market.db")
source.backup_to("backups/market.snapshot.db")

# Para restaurar, prefira um caminho de destino separado até validar:
restored = Database("memory/market.restore-test.db")
restored.restore_from("backups/market.snapshot.db")
```

Teste a restauração em caminho separado antes de substituir o banco ativo. Isso não substitui cópia de diretórios/configuração nem retenção externa.

## Dados históricos CSV

`CsvHistorySource` permite importar CSV local sem rede. Cada origem deve ser registrada explicitamente com a classe do ativo. Colunas `symbol` e `timeframe` no CSV são opcionais:

```python
from investai_core import Database, AssetClass
from investai_data import CandleStore, CsvHistorySource, DataService, ProviderRegistry

registry = ProviderRegistry()
registry.register(CsvHistorySource(
    "dados/ativo.csv",
    asset_class=AssetClass.EQUITY,
))
service = DataService(registry, CandleStore(Database("memory/market.db")))
result = service.fetch("csv_history", "PETR4", "1d", limit=500)
```

A estrutura exata das colunas está documentada em `investai_data/README.md`.

## Backtest e limites do modelo

O backtester suporta posições LONG e SHORT com colateral 1:1, execução conservadora de stops por gap e custos parametrizados. Isso **não** representa futuros, margem alavancada, empréstimo de ativos, funding, borrow fees, liquidação, fila de ordens, profundidade de livro ou latência. O modelo deve ser tratado como laboratório de estratégia, não como simulador de corretora.

O walk-forward exige janelas contíguas e sem sobreposição. O block bootstrap permite estimar distribuições empíricas reamostrando retornos em blocos, mas não é previsão e não elimina o risco de mudança de regime. Ambos não substituem validação fora da amostra, análise de sensibilidade e controle de múltiplos testes.

## Limitações conhecidas e trabalho futuro

- Sem integração LLM (local ou nuvem); o BRAIN usa regras determinísticas e RAG extrativo com citações.
- Sem execução por corretora, paper trading conectado ou gestão de ordens reais.
- Sem derivativos completos: funding, margem, liquidação, contratos, opções e futuros não são modelados.
- Providers REST dependem de rede, disponibilidade e mudanças de API; ainda exigem testes contratuais periódicos contra os serviços externos.
- Stress testing implementado é linear de primeira ordem; ainda faltam cenários com volatilidade/correlação dinâmicas, fatores, liquidez, funding e convexidade.
- Sem otimização de carteira robusta multiobjetivo, atribuição de risco por fator ou otimização com restrições realistas.
- O motor legado agora só permite apertar stops existentes; ainda exige teste de persistência/crash e execução concorrente no Android.
- Validação nativa no Termux/Android ainda precisa ser executada no dispositivo de destino.

Consulte `docs/ARCHITECTURE_STATUS.md`, `docs/ROADMAP.md` e `docs/TERMUX_VALIDATION.md` para o estado e os próximos marcos.
