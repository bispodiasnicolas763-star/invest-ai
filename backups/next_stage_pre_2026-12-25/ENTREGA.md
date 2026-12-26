# Entrega consolidada — INVEST AI

Data: 25/12/2026 | Versão declarada: 0.2.0 | Estado: SIMULATION / advisory-only.

## Conteúdo

Esta pasta contém o projeto consolidado (núcleo legado + cinco pacotes modulares), testes, documentação, workflow de CI, scripts de qualidade e backups selecionados dos arquivos modificados. `PATCH_FULL_PROGRESS.diff` contém as diferenças textuais em relação ao ZIP modular original recebido. `MANIFEST.sha256` permite conferir a integridade dos arquivos.

## Validação reproduzida

- 626 testes e 214 subtestes aprovados.
- `compileall` aprovado.
- 90,3% de cobertura branch agregada nos cinco pacotes `investai_*` (não inclui `core/`, `simulation/`, `markets/`).
- Quatro smoke tests do legado aprovados.
- Nenhum `ResourceWarning` no comando da suíte.
- Ambiente: Linux x86_64, Python 3.13.5, SQLite 3.46.1, pytest 9.0.2.

Isso não é validação Termux: no ambiente desta execução `PREFIX` não estava definido. O script `scripts/termux_validate.sh` foi incluído para registrar ambiente e rodar a regressão no aparelho.

## Instalação de teste no Termux

1. Não sobrescreva sua pasta funcional. Mantenha esta versão como candidata separada.
2. No Termux, execute `termux-setup-storage` se o ZIP estiver em Downloads; instale Python e unzip com `pkg install python unzip`.
3. Extraia o ZIP para uma pasta nova, entre nela e execute:

```bash
python -m pip install -r requirements-dev.txt
bash scripts/termux_validate.sh
```

4. Preserve a saída integral. Só substitua a pasta principal depois de validar no aparelho e fazer backup dos bancos/dados.

## Segurança e procedência

- Nenhuma credencial de corretora foi adicionada.
- Nenhuma ordem real é enviada ou autorizada.
- Não houve push, commit ou merge no GitHub; a cópia original de `main` permanece intacta.
- O diretório não contém metadados Git completos.
- O block bootstrap e o stress test são ferramentas de pesquisa, não previsões. As limitações estão em `README.md`, `SECURITY.md` e `docs/`.
