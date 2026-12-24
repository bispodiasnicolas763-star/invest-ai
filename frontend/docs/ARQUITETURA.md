# Arquitetura do frontend

## Caminho de um dado

```
página  ->  services/data-service.js  ->  modo demo: demo/provider.js
                                      ->  modo API:  services/http-client.js
        <-  adapters/ui-adapter.js    <-  resposta bruta, no formato do núcleo
```

1. A página pede um dado pelo nome do contrato: `query('risk.state')`.
2. O serviço de dados decide a origem. A página não sabe qual foi.
3. As duas origens respondem no mesmo formato bruto, com os nomes de campo do Python.
4. O UI Adapter confere os campos e devolve o formato que as telas usam.
5. A página recebe um Resource: estado, dado, procedência e mensagem.

Se o backend mudar um nome de campo, só `adapters/ui-adapter.js` muda.

## Pastas e responsabilidades

| Pasta | Responsabilidade | Não pode |
| --- | --- | --- |
| `pages/` | Montar uma área | Chamar a rede ou importar dados demonstrativos |
| `components/` | Peças visuais reutilizáveis | Conhecer contratos do backend |
| `state/` | Preferências, sessão, registros locais | Guardar credencial ou dado financeiro real |
| `services/` | Origem dos dados, HTTP, conexão | Traduzir campos |
| `adapters/` | Validar e traduzir | Fazer pedidos |
| `config/` | Áreas, módulos, contratos | Guardar segredos |
| `demo/` | Dados sintéticos e motores de demonstração | Ser usada no modo API |

A estrutura segue a sugerida na missão, com três acréscimos: `state/` e `adapters/` separam o que mudaria por motivos diferentes, e `demo/` pode ser apagada quando o backend estiver completo. O CSS e o JavaScript ficam em `assets/`, junto da fonte e dos ícones.

## Estados

| Estado | Quando |
| --- | --- |
| Carregando | Pedido em andamento |
| Pronto | Dado válido, com selo de procedência |
| Dados indisponíveis | Resposta vazia |
| Erro | Resposta 4xx ou 5xx, tempo esgotado ou contrato quebrado |
| Backend desconectado | Ninguém respondeu no endereço |
| Módulo ainda não implementado | Resposta 404 ou 501 |

`fill()`, em `components/states.js`, cuida de todos eles. Para vê-los sem backend, use Configurações, Fontes de dados, Inspecionar estados.

## Procedência

Cada resposta traz `meta.provenance`. O selo aparece no título da célula.

| Selo | Significado |
| --- | --- |
| DEMO | Sintético, gerado na interface |
| SIMULAÇÃO | Conta virtual do backend |
| HISTÓRICO | Dado histórico do backend |
| BACKEND | Observado pelo backend |
| NAVEGADOR | Medido neste navegador |
| LOCAL | Gravado só neste navegador |
| REFERÊNCIA | Bibliografia ou documentação |
| ESPELHO DO CÓDIGO | Cópia somente leitura de `config/settings.py` |
| ORIGEM NÃO INFORMADA | O backend não declarou. A interface não presume que seja real |

## Segurança

- A política em `index.html` bloqueia scripts e estilos embutidos e só permite conexão com a própria origem, `127.0.0.1` e `localhost`.
- O cliente HTTP só chama endpoints de `config/endpoints.js`, com o método declarado. Recusa caminhos de ordem, execução ou desvio do Risk Gate, mesmo que alguém os acrescente ao registro.
- Não envia cookies nem credenciais e recusa redirecionamentos.
- Todo texto externo é escapado antes de entrar na página.
- Se o backend informar `execution` diferente de `DISABLED`, a faixa do topo vira um alerta.
- Os limites de risco são somente leitura. Não há contrato para mudá-los.

Essas proteções valem na interface. O backend precisa repetir as dele: a autoridade é do núcleo.

## Criar uma área

1. Inclua um item em `PAGES`, em `config/modules.registry.js`.
2. Crie o arquivo em `pages/`, exportando `default { mount(root, { params, query, signal }) }`.
3. Registre contratos novos em `config/endpoints.js` e o adaptador em `adapters/ui-adapter.js`.
4. Ofereça o dado demonstrativo em `demo/provider.js`.

Menu, roteador, busca e Configurações reconhecem a área sozinhos. Use `signal` em todo evento e temporizador: ele encerra tudo quando a pessoa sai da tela.

## Dados demonstrativos

- Os preços são gerados por um sorteio com semente fixa, terminando em 30/06/2026 20:00 UTC. Os níveis são plausíveis, mas nenhum veio de mercado.
- `demo/core-port.js` repete em JavaScript as fórmulas do núcleo. `tests/parity.test.mjs` compara as duas versões.
- A conta demonstrativa também encerra posições quando o regime vira. O núcleo hoje só encerra por stop.
- O backtest gera o sinal no fechamento e executa na abertura da barra seguinte, com taxa e slippage. Os últimos 30% do período ficam fora da amostra.
