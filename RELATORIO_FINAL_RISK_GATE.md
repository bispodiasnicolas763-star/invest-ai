> **HISTÓRICO / SUPERADO:** fotografia de 24/12/2026 (499 testes). A consolidação de 25/12 e a validação final estão em `RELATORIO_PROGRESSO_INTEGRAL.md` e `TEST_RESULTS.txt`.

# INVEST AI — Entrega de hardening do Risk Gate

Data: 2026-12-24  
Base: `arena/70cc7e48-invest-ai` — pacote recebido com referência `2fe868c`  
Modo: SIMULATION; execução financeira real permanece desativada.

## Alterações aplicadas

1. `core/risk/manager.py`
   - Validação estrutural dos campos da autorização antes da serialização/HMAC.
   - Rejeição explícita de booleanos em campos inteiros/numéricos, tipos incorretos, strings vazias, nonce/assinatura fora do formato, NaN, infinito e inteiros grandes demais para conversão `float`.
   - Verificação de limites, coerência stop/entrada/lado, TTL máximo e timestamps.
   - Falhas de estrutura são convertidas em `RiskBlockedError` controlado.

2. `simulation/engine.py`
   - Validação estrutural ocorre antes de comparar a conta; a assinatura continua sendo verificada antes de autorizar a operação.
   - A verificação de nonce utiliza a conexão SQLite da abertura.
   - `BEGIN IMMEDIATE` passa a ocorrer antes da revalidação de risco. A avaliação do saldo, exposição e PnL é feita enquanto a transação de escrita impede outra abertura concorrente de avançar até a confirmação da primeira.
   - Consumo do nonce, débito do caixa, posição e evento permanecem na mesma transação.

3. `tests/test_risk_gate.py`
   - Novo teste adversarial com 17 variações de autorização malformada, incluindo inteiro de 10.000 dígitos.
   - Novo teste concorrente com duas autorizações emitidas antes da abertura; verifica uma única abertura e um único nonce consumido.

## Validação executada nesta cópia

Ambiente: Linux x86_64, Python 3.13.5, pytest 9.0.2.

Comando:

```bash
python -m pytest tests/ investai_core/tests investai_data/tests investai_quant/tests investai_risk/tests investai_brain/tests tests_integration -q
```

Resultado:

```text
499 passed, 68 subtests passed in 4.91s
```

Também executado:

```bash
python -m compileall -q core simulation tests
python -m pytest tests/test_risk_gate.py -q
```

Resultado do Risk Gate:

```text
27 passed, 17 subtests passed
```

## Arquivos alterados

- `core/risk/manager.py`
- `simulation/engine.py`
- `tests/test_risk_gate.py`

Backups dos três arquivos originais estão em `backups/risk_gate_pre_hardening/`. O diff completo está em `PATCH_RISK_GATE_HARDENING.diff`.

## Limites da validação

- Os testes foram executados nesta cópia Linux/Python 3.13.5, não no Termux/Android do usuário.
- Não houve teste contra corretora, exchange, credenciais ou dinheiro real.
- O `main` do GitHub não foi alterado e nenhum PR foi mesclado.
- O hardening continua sendo uma barreira dentro do mesmo processo Python; não impede um atacante com execução arbitrária no processo de ler segredos privados, monkeypatchar métodos ou escrever diretamente no SQLite.
- Os pacotes modulares permanecem separados do núcleo legado; esta entrega não os integra automaticamente.
