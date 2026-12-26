# Segurança e limites operacionais

## Modelo de ameaça coberto

- Entrada de dados numéricos e OHLCV malformados, não finitos ou extremos.
- Repetição de autorizações e concorrência em aberturas simuladas.
- Corrida entre processos/threads em migrações, nonce, auditoria e aprendizado.
- Backup/restauração de SQLite com snapshot consistente, verificação de integridade e publicação sem sobrescrita implícita.
- Corrupção de sequência/hash no log de auditoria.
- Importações proibidas entre a camada consultiva BRAIN e o motor de execução.
- SQL dinâmico de nomes de tabela, limitado por validação de identificadores.

## Invariantes

- `AppConfig` aceita apenas `SIMULATION`; negociação real não faz parte desta versão.
- A emissão de autorização simulada exige Risk Gate compatível.
- A abertura é revalidada sob `BEGIN IMMEDIATE`, e o nonce é consumido na mesma transação que persiste a posição.
- A camada BRAIN não importa o motor, o núcleo legado de execução ou o pacote RISK.
- Segredos não devem ser gravados em código, banco de dados, relatórios ou issues.

## Observabilidade 0.8.0

- O banco de observabilidade deve ser separado do banco do SimulationEngine, do RISK e dos bancos legados.
- Eventos e metricas sao append-only por API e triggers SQLite; alteracoes acidentais sao bloqueadas e a cadeia de eventos e verificavel por SHA-256.
- A hash-chain nao e assinatura/ancoragem externa: quem controla integralmente o arquivo pode remover triggers e reescrever toda a cadeia. Faça backup e, para maior garantia, ancore periodicamente o hash final fora do dispositivo.
- Alertas nao executam acoes corretivas, nao alteram politicas e nao autorizam ordens. `UNKNOWN` nao resolve alertas existentes.
- Sem notificacoes externas, painel, scheduler, retencao automatica ou exporter nesta release.

## O que esta versão não cobre

Não é uma auditoria de segurança independente, nem uma certificação. O backup local não criptografa nem envia cópia para fora do dispositivo. Não inclui teste de intrusão, fuzzing prolongado, modelagem formal, revisão criptográfica independente, pentest Android, proteção do dispositivo comprometido, rotação de chaves, corretoras, assinatura de ordens reais ou armazenamento seguro de credenciais.

## Reporte

Não publique chaves, tokens, dumps de contas ou dados pessoais. Para reportar falhas, forneça versão/commit, ambiente, passos mínimos de reprodução e logs sanitizados. Mantenha qualquer validação de integração em conta sandbox/paper trading e sem capacidade de enviar ordens reais.
