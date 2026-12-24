# INVEST AI, Command Center

Interface principal do INVEST AI. É um conjunto de arquivos estáticos (HTML, CSS e módulos JavaScript) servido por um servidor HTTP local. Não precisa de Node.js, de compilação nem de internet.

**Situação atual:** o núcleo Python ainda não tem API HTTP. Por isso a interface abre em modo demonstrativo, com dados sintéticos marcados com o selo DEMO. A execução real está desativada e não há botão, rota nem contrato para ela.

## Baixar

- Pela interface: Configurações, Instalação, botão Baixar zip. O pacote é montado no aparelho, sem internet.
- Pelo GitHub: pasta `entrega/` do repositório, arquivo `invest-ai-command-center-1.1.0.zip`.

## Instalar no Termux

1. Instale o Python e o unzip:

```
pkg update
pkg install python unzip
```

2. Permita o acesso à pasta de downloads e extraia o pacote na raiz do projeto. Os caminhos já vêm certos: tudo entra em `frontend/`.

```
termux-setup-storage
mkdir -p ~/invest-ai
unzip ~/storage/downloads/invest-ai-command-center-1.1.0.zip -d ~/invest-ai
```

Se você já tem o repositório com a pasta `frontend/`, pule este passo.

## Iniciar

```
cd ~/invest-ai/frontend
python -m http.server 8080 --bind 127.0.0.1
```

Abra `http://127.0.0.1:8080` no navegador do celular. Para encerrar, use Ctrl + C no Termux.

- Mantenha `--bind 127.0.0.1`. Assim a página só abre no próprio aparelho.
- Se o Android encerrar o Termux em segundo plano, rode `termux-wake-lock` antes de iniciar.
- No Chrome, "Adicionar à tela inicial" cria um atalho. O servidor precisa estar rodando para o atalho abrir.

## Problemas comuns

| O que aparece | O que fazer |
| --- | --- |
| "Abrindo o Command Center" não some | A página foi aberta como arquivo. Use o servidor e o endereço `http://127.0.0.1:8080`. |
| "Address already in use" | Outra cópia está rodando. Encerre com Ctrl + C ou troque 8080 por 8081. |
| A tela mostra uma versão antiga | Recarregue sem cache ou limpe os dados do site. Isso apaga rascunhos locais: exporte antes em Configurações, Geral. |
| "Backend desconectado" | O modo Backend local está ligado e não há API no endereço. Volte para Demonstração em Configurações, Fontes de dados. |
| Um gráfico ou ícone falta | Abra System Monitor, Diagnóstico. A tela diz qual verificação falhou. |

## Dependências

| Para | Precisa de |
| --- | --- |
| Usar | Python 3 e um navegador atual (Chrome 108 ou mais novo, ou equivalente) |
| Rodar os testes de unidade | Node.js 20 ou mais novo |
| Rodar os testes de navegador | Node.js, `playwright-core` e um Chromium |

Nenhuma biblioteca JavaScript é usada. A fonte Archivo e os ícones Tabler estão na pasta `assets/`. As licenças estão em `LICENCAS.md`.

## Pastas

```
frontend/
  index.html               página única, com política de segurança de conteúdo
  manifest.webmanifest     atalho na tela inicial
  assets/css/              tokens (cores e medidas), base, estrutura, componentes, páginas
  assets/js/main.js        inicialização
  assets/js/lib/           DOM, formatos, indicadores, estatística, roteador
  assets/fonts/, icons/    fonte e ícones locais
  config/                  aplicação, módulos e áreas, mercados, contratos planejados
  state/                   preferências, sessão, registro de eventos, dados locais
  services/                acesso a dados, cliente HTTP, conexão, diagnóstico
  adapters/                UI Adapter: formato do backend para o formato das telas
  components/              peças reutilizáveis e gráficos em Canvas e SVG
  pages/                   uma tela por área
  demo/                    dados e motores demonstrativos
  docs/                    arquitetura, contratos, estado das funções, testes
  tools/                   gerador do pacote zip, só para desenvolvimento
  tests/                   testes de unidade, paridade com o núcleo e navegador
```

## Conectar ao núcleo Python

1. Implemente os endpoints de `docs/CONTRATOS_API.md`. Podem entrar um a um: o que faltar aparece como "Módulo ainda não implementado".
2. Em Configurações, Fontes de dados, escolha Backend local e informe o endereço.
3. Use Testar conexão.

No modo Backend local, uma falha nunca é trocada por dado demonstrativo.

## Gerar o pacote depois de mudar arquivos

Com Node.js 20 ou mais novo, dentro de `frontend/`:

```
node tools/package.mjs
```

O comando atualiza a lista em `config/package-files.js` e grava o zip em `../entrega/`. Um teste falha se a lista ficar desatualizada.

## Mais documentos

- `docs/ARQUITETURA.md`: camadas, estados, segurança e como criar uma área.
- `docs/CONTRATOS_API.md`: os 32 endpoints planejados.
- `docs/ESTADO.md`: o que é demonstração, o que não está conectado e as limitações.
- `docs/TESTES.md`: como rodar os testes e os resultados obtidos.
