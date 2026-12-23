# INVEST AI — Risk Gate corrigido (candidato isolado)

Esta pasta deriva do pacote Arena `arena/70cc7e48-invest-ai`. O pacote original foi preservado; as correções estão somente nesta cópia.

## Correções implementadas nesta revisão

1. Abertura de posição: `BEGIN IMMEDIATE` agora é iniciado antes da revalidação do Risk Gate. A revalidação, consumo do nonce e gravação da posição/saldo/evento ocorrem sob a mesma transação SQLite.
2. Stops: uma posição aberta não pode ter o stop afastado. Stops podem ser apertados; posições legadas sem stop podem receber proteção inicial.
3. Risco agregado: o Risk Manager reserva o risco estimado até os stops de todas as posições abertas, incluindo taxas e slippage. Uma posição aberta sem stop bloqueia novas aberturas.
4. Candles: `save_candles` usa UPSERT, atualizando candles em formação, e valida valores OHLCV finitos e relações de preço.
5. Monitoramento: erros ao fechar uma posição são reportados por posição e não interrompem a verificação das demais.
6. Quantidade: o cálculo mantém precisão interna sem arredondamento prematuro para 8 casas; tolerância de comparação reduzida.
7. Testes adversariais adicionais: lock transacional, reserva de risco aberto, bloqueio por posição desprotegida, atualização de candle, validação OHLCV e isolamento de falha no monitoramento.

## Validação executada

- Comando: `python -m unittest discover -s tests -v`
- Resultado: 136 testes aprovados.
- Ambiente de execução desta revisão: Python 3.13 (não é o Termux Android do usuário).
- Não foi executada integração com API de mercado real nem operação financeira real.

## Limitações ainda abertas

- O monitor de stops continua sendo acionado pelo chamador; este pacote não instala um serviço persistente de polling nem garante monitoramento 24/7.
- O mecanismo SQLite/HMAC protege contra chamadas acidentais e fluxos normais, mas não contra um invasor com controle do mesmo processo Python, acesso à chave em memória ou escrita direta no banco.
- A estimativa de risco agregado supõe execução no stop; gaps extremos podem produzir perdas superiores.
- A validação ainda precisa ser reproduzida no Termux com Python 3.14 e com o banco de dados de teste/backup do projeto.
- O projeto continua exclusivamente em SIMULATION; execução real permanece desativada.

## Aplicação

Não copie esta pasta sobre `~/invest-ai` e não substitua a `main`. Primeiro faça backup e teste em clone/branch isolada. A validação no Termux é obrigatória antes de qualquer integração.
