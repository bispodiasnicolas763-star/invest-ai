# Relatorio tecnico — INVEST AI 0.8.1

**Release:** 0.8.1, manutencao sobre 0.8.0.
**Data:** 26/12/2026.
**Modo:** `SIMULATION / advisory-only`.
**Objetivo:** eliminar incompatibilidade de backup SQLite observada em Termux/Python 3.14.11 e fechar resposta HTTPError apos status 429/503.

## 1. Evidencia de origem

Na primeira execucao nativa da 0.8.0 informada pelo usuario, o ambiente foi Android 17/aarch64, Python 3.14.11 e SQLite 3.55.0. A suite registrou 825 testes aprovados, duas falhas e 1.115 subtestes aprovados. As duas falhas foram:

- `test_backup_link_race_does_not_overwrite_target`: `unittest.mock.patch` nao encontrou `investai_core.storage.os.link`.
- `test_verified_backup_and_restore`: a implementacao chamou `os.link`, ausente naquela build de Python Android.

Tambem houve `ResourceWarning` relacionado a um `HTTPError 429` mantido aberto.

## 2. Correcao de backup SQLite

O caminho `overwrite=False` nao utiliza mais hard links. Depois de criar o snapshot temporario com a API nativa de backup SQLite, a rotina confirma `PRAGMA integrity_check` e `PRAGMA foreign_key_check`, fecha as conexoes e reserva o destino com `os.open(..., O_CREAT | O_EXCL, 0o000)`.

A reserva exclusiva impede que outra chamada cooperante deste mesmo componente reserve o mesmo nome. O arquivo temporario ja validado e entao publicado por `os.replace`, dentro do mesmo diretorio/filesystem. A reserva e mantida aberta para acompanhar a identidade do inode. Em falhas, a limpeza compara `(st_dev, st_ino)` e remove apenas o inode criado pela propria chamada; se o destino foi substituido por outro arquivo, esse arquivo e preservado.

`overwrite=True` continua separado e explicito; utiliza `os.replace` diretamente porque a substituicao foi autorizada pelo chamador.

### Propriedades e limites

- `O_EXCL` e a primitiva portavel usada para impedir duas chamadas cooperantes de criarem o mesmo destino.
- A reserva fica com permissao `000` durante a curta janela anterior ao rename, reduzindo a possibilidade de leitura de um arquivo placeholder vazio.
- A publicacao do snapshot validado e feita em uma operacao de rename.
- Se o processo for encerrado abruptamente entre a reserva e o rename, pode restar um placeholder vazio sem permissao. Ele nao deve ser interpretado como backup valido; a remocao requer verificar que e um placeholder orfao, nunca apagar automaticamente um destino existente sem verificacao.
- A protecao cobre publicadores que seguem o protocolo O_EXCL; um processo externo que deliberadamente remova a reserva pode interferir no caminho. A rotina verifica identidade antes da substituicao e na limpeza, mas nao implementa o syscall especifico Linux `renameat2(RENAME_NOREPLACE)`.

## 3. Correcao HTTP

`urllib.error.HTTPError` tambem carrega a resposta HTTP file-like. O handler agora fecha `exc.fp` antes de converter o erro em `ProviderError`. O status e a semantica de erro permanecem iguais; nenhuma resposta de erro vira dado de mercado.

## 4. Testes adicionados/alterados

- Corrida: outro publicador cria o destino entre a verificacao inicial e `O_EXCL`; o arquivo concorrente e preservado.
- Falha de publicacao: o rename falha e a reserva propria e removida; arquivo temporario e limpo.
- Substituicao externa da reserva: a limpeza nao remove o arquivo que assumiu o caminho.
- Caminho de backup funciona mesmo quando `os.link` nao esta disponivel.
- Dois backups concorrentes para o mesmo destino resultam em exatamente um publicador e um bloqueio; o banco final passa em `integrity_check`.
- O snapshot restaurado continua passando em `integrity_check`.
- `HTTPError 429` fecha a resposta subjacente.

## 5. Validacao reproduzida

- Linux x86_64, Python 3.13.5, pytest 9.0.2.
- 832 testes e 1.115 subtestes aprovados.
- Compilacao aprovada.
- Cobertura combinada dos sete pacotes modulares: 90,4%.
- Nenhum `ResourceWarning` observado na execucao final de cobertura.

O patch incremental foi aplicado em uma copia limpa da 0.8.0 sem conflitos; o manifesto de 245 arquivos foi verificado; compileall e a suite nessa copia atualizada passaram (832 testes/1.115 subtestes). A comparacao de blobs GitHub confirmou que os arquivos-base criticos usados para construir o patch correspondem a branch publicada. O ZIP final passou em `unzip -t`, foi extraido em diretorio limpo e repetiu 245/245 hashes, compileall e 832 testes/1.115 subtestes, com 90,4% de cobertura. A validacao nativa da 0.8.1 ainda precisa ser repetida no Android/Termux. A execucao Linux comprova regressao nesta plataforma, nao compatibilidade total do Python 3.14.11 do aparelho.

## 6. Seguranca e distribuicao

- Modo consultivo/simulacao mantido.
- Nenhuma credencial de corretora, ordem real ou integracao de execucao adicionada.
- A 0.8.0 original e preservada como referencia.
- `main` nao foi alterada; esta sessao nao fez commit/push/merge no GitHub.
