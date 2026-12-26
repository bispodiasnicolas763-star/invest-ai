# Entrega consolidada — INVEST AI 0.8.1

**Data:** 26/12/2026 | **Estado:** SIMULATION / advisory-only.

## Escopo

Release de manutencao sobre 0.8.0, motivada pela primeira validacao real no Termux: Android 17/aarch64, Python 3.14.11 e SQLite 3.55.0. Na 0.8.0, a suite nativa apresentou 825 aprovados e duas falhas relacionadas a ausencia de `os.link`.

## Correcoes

- Backup SQLite sem sobrescrita nao depende mais de `os.link`.
- A rotina reserva o destino com `O_CREAT | O_EXCL`, mantendo-o sem permissao de leitura durante a curta janela de publicacao, e substitui a reserva pelo snapshot temporario somente depois de validacao SQLite.
- A limpeza verifica dispositivo/inode e preserva arquivo concorrente que tenha substituido a reserva.
- `overwrite=True` continua sendo a unica forma de substituir um backup existente.
- `HTTPError` fecha a resposta subjacente antes de gerar `ProviderError`, eliminando o vazamento do descritor em respostas 429/503.
- Testes cobrem corrida de criacao, ausencia de `os.link`, falha de publicacao, preservacao de destino concorrente e fechamento HTTP.

## Validacao reproduzida nesta sessao

- Ambiente: Linux x86_64, Python 3.13.5, pytest 9.0.2, SQLite do ambiente Linux.
- `compileall`: aprovado.
- `pytest -q`: **832 passed, 1.115 subtests passed**.
- `scripts/run_quality.sh --coverage`: aprovado, sem `ResourceWarning` observado, cobertura combinada de 90,4% nos sete pacotes modulares.
- Patch incremental aplicado em copia limpa da 0.8.0: manifesto 245/245, compileall e suite 832/1.115 aprovados.
- ZIP final: `unzip -t`, extracao limpa, manifesto 245/245, compileall e suite 832/1.115 aprovados.

## Limites

- A 0.8.1 ainda precisa ser executada no Android/Termux para comprovar que os dois problemas observados foram resolvidos no dispositivo.
- Linux nao e evidencia de validacao nativa Android.
- Nenhuma corretora, credencial de execucao ou ordem real foi habilitada.
- Nao houve alteracao na branch `main`; a 0.8.0 permanece como referencia original.

Consultar `TEST_RESULTS.txt`, `RELATORIO_ETAPA_0_8_1.md`, `MANIFEST.sha256` e o patch incremental para evidencias.
