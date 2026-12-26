# Validação no Termux / Android

Esta lista é o procedimento de validação local; não deve ser confundida com testes já executados no aparelho.

## 1. Preparação segura

```bash
pkg update
pkg install python git unzip
cd ~/invest-ai
python --version
python -c 'import sqlite3, sys; print(sys.version); print(sqlite3.sqlite_version)'
```

Antes de substituir uma instalação existente, faça cópia:

```bash
cd ~
cp -a invest-ai "invest-ai.backup.$(date +%Y%m%d-%H%M%S)"
```

## 2. Ferramentas de desenvolvimento

```bash
cd ~/invest-ai
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

## 3. Qualidade e regressão

```bash
bash scripts/termux_validate.sh
```

Com cobertura:

```bash
bash scripts/run_quality.sh --coverage
```

## 4. Smoke tests do legado

```bash
for t in test_market test_risk test_risk_advanced test_strategy_lab; do
  PYTHONPATH=. python "tests/$t.py" || exit 1
done
```

## 5. Integridade SQLite

Use apenas uma cópia de banco de testes. Para cada banco aplicável, rode `PRAGMA integrity_check;` e registre o resultado. Não execute migrações em bancos de produção sem backup restaurável.

## 6. Critérios de aceite do aparelho

- Toda a suíte e compilação passam no Python efetivamente instalado pelo Termux.
- Nenhum `ResourceWarning` de conexão SQLite permanece.
- Os testes concorrentes/migração não ficam presos e não geram duplicidade.
- Reinício do processo não corrompe cache, memória, auditoria ou simulação.
- Testes de rede são separados dos testes offline; falha da API nunca inventa dados.
- O projeto continua em `SIMULATION`; não inserir credenciais de execução nem ativar integração real.

Registrar: modelo Android, ABI, versão Termux, Python, SQLite, comando, saída integral e commit/hash do ZIP testado.

## 0.8.0 — instalação paralela recomendada

A entrega deve ser inicialmente extraída em uma pasta nova, sem sobrescrever a versão já utilizada. Exemplo, assumindo que o ZIP esteja no diretório de downloads:

```bash
mkdir -p ~/releases/invest-ai-0.8.0
unzip ~/storage/downloads/INVEST_AI_0_8_0_2026-12-25.zip -d ~/releases/invest-ai-0.8.0
cd ~/releases/invest-ai-0.8.0/INVEST_AI_0_8_0_2026-12-25
sha256sum -c MANIFEST.sha256
bash scripts/termux_validate.sh
```

Só depois de todos os testes passarem no aparelho, compare configurações e dados locais manualmente. Não copie bancos por cima, não misture diretórios `memory/` e não aplique o patch a uma instalação modificada sem backup restaurável. Para a atualização incremental, a base deve ser uma cópia limpa da versão 0.7.0; valide `PATCH_0_8_0.diff` antes de qualquer substituição.
