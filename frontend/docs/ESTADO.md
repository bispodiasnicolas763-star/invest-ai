# Estado das funções

Referência: interface 1.1.0 e núcleo 0.1.0, commit `2fe868c`.

## Resumo

Nada nesta versão está conectado ao backend, porque o núcleo não tem API HTTP. Toda tela com dado do sistema usa dado demonstrativo. O modo Backend local está pronto e foi testado contra um servidor de teste, não contra o núcleo.

## Por área

| Área | Funciona de verdade no navegador | É demonstração | Espera o backend |
| --- | --- | --- | --- |
| Dashboard | Gráfico, alertas calculados, navegação | Conta, decisões, preços | Todos os valores |
| Market Intelligence | Indicadores, zoom, comparação, correlação, exportação | 17 ativos com preços sintéticos | Candles e cotações |
| AI Core | Conversa, histórico local, filtros, exportação | Respostas montadas por regras, sem modelo de IA | Modelo, relatórios, hipóteses |
| Strategy Lab | Cadastro de rascunho, comparação, exportação | 7 estratégias e avaliações | Biblioteca e versões oficiais |
| Backtesting | Motor completo em JavaScript, custos, métricas, relatório | Histórico sintético | Execução no núcleo com dados reais |
| Risk Management | Calculadora com a fórmula do núcleo, filtros, exportação | Conta, bloqueios e auditoria | Estado real do Risk Gate |
| Knowledge Center | Busca por palavras, filtros, documentos locais | Nada: a bibliografia é real | Busca semântica e indexação |
| Learning & Evolution | Comparação de versões, filtros | Experimentos e critérios | Registro oficial |
| System Monitor | Diagnóstico, uso do navegador, eventos da interface | Estado dos módulos e eventos do sistema | CPU, memória, banco, processos |
| Configurações | Tema, texto, densidade, fuso, fonte de dados, menu, download do aplicativo em zip | Cenários demonstrativos | Integrações e modelos |

## Não implementado, e avisado na tela

- Busca semântica: precisa de modelo de embeddings.
- Uso de recursos do processo Python.
- Avaliação de modelos de IA.
- Coleta de forex, ações, índices e commodities: o núcleo só coleta BTCUSDT, ETHUSDT e XRPUSDT.
- Mercados futuros: há um espaço reservado em Cobertura.

## Limitações conhecidas

- A interface não foi aberta em um aparelho Android nem no Termux. Os testes usaram Chromium sem tela, com toque e larguras de celular emulados.
- Só o Chromium foi testado. Firefox e Safari não foram.
- Os textos da interface estão só em português.
- Não funciona sem o servidor local: não há service worker.
- O backtest demonstrativo opera uma posição por vez e não modela liquidez, funding nem latência.
- Experimentos usam três ativos sintéticos. Servem para mostrar o método, não para concluir algo sobre o mercado.
- `GET /ai/threads` está reservado no contrato, mas nenhuma tela o usa: o histórico de conversas é só local.
- Rascunhos, conversas e execuções ficam só no navegador. Limpar os dados do site apaga tudo.
- As referências sem DOI (três livros) não foram conferidas em base externa.

## Observações sobre o núcleo

Encontradas ao comparar a interface com o código. Nada foi alterado.

1. **Quantidade aprovada e depois recusada.** `RiskManager.evaluate` arredonda a quantidade para 8 casas. Quando o limite de 20% é o que manda e o arredondamento sobe, a exposição passa do teto por uma fração de centavo e `SimulationEngine.open_position` recusa. Em 400 entradas aleatórias em BTC, em conta nova e com stop a 1%, 218 foram recusadas: exatamente as que arredondaram para cima. A falha é segura: nenhuma posição passa do limite, mas o simulador perde entradas válidas. Em uma cópia do código fora do repositório, trocar o arredondamento por um para baixo levou as recusas de 218 para 0, com os 110 testes do núcleo passando.
2. **Quantidade residual.** Com o teto quase todo ocupado, o RiskManager pode aprovar quantidades minúsculas, inclusive zero depois do arredondamento. A de zero é recusada na abertura; as minúsculas viram posições sem efeito prático. Um valor mínimo por posição é uma saída possível, ainda não testada.

As duas correções mexem no núcleo financeiro e dependem da sua autorização.
