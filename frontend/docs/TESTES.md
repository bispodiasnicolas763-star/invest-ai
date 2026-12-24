# Testes

## Como rodar

Não são necessários para usar a interface. Rode dentro de `frontend/`.

Unidade, com Node.js 20 ou mais novo, sem instalar nada:

```
node --test tests/*.test.mjs
```

Navegador, com `playwright-core` e um Chromium instalados fora do projeto:

```
PLAYWRIGHT=/caminho/node_modules/playwright-core/index.mjs \
CHROMIUM_PATH=/caminho/chromium \
node --test tests/browser/interface.test.mjs
```

A suíte de navegador sobe os próprios servidores e leva cerca de 7 minutos.

Núcleo, na raiz do projeto, com `pytest` instalado:

```
python -m pytest -q
```

Para refazer os valores de comparação depois de uma mudança no núcleo, rode `python tests/generate_parity.py` dentro de `frontend/`. Ele importa as classes reais e usa bancos temporários.

## Resultados

Data: 23/12/2026. Ambiente: Debian 12, Node.js 22.22.3, Python 3.11.2, Chromium 158 sem tela.

| Conjunto | Resultado |
| --- | --- |
| Unidade | 32 passaram, 0 falharam |
| Navegador | 21 passaram, 0 falharam |
| Núcleo, em uma cópia do repositório | 110 passaram, mais 51 subtestes |

### O que os testes de unidade cobrem

- **Paridade com o núcleo:** 40 casos de análise e 60 contas simuladas comparados com as classes Python reais. Os limites exibidos são iguais aos de `config/settings.py`.
- **Contratos:** os endpoints com dado demonstrativo passam pelo adaptador nos três cenários. Resposta fora do contrato gera erro com o nome do campo.
- **Cliente HTTP:** só aceita endereço local, recusa caminhos de execução financeira, não envia cookies, não segue redirecionamento.
- **Pacote zip:** a lista é igual aos arquivos da pasta, cada arquivo sai sem alteração, e uma falha de leitura gera aviso em vez de um zip incompleto.
- **Código:** nenhum recurso externo, nenhuma credencial, todos os imports e ícones existem, páginas não importam dados demonstrativos.

### O que os testes de navegador cobrem

- Todas as rotas em 360, 393, 768, 1024, 1440 e 1920 pixels: sem erro no console, sem rolagem lateral, gráficos desenhados, selo de procedência presente.
- 356 botões, seletores e opções acionados um a um. Cada um precisa produzir um efeito visível.
- Todos os links internos levam a uma rota existente.
- Estados forçados: carregando, desconectado, erro, sem dados e não implementado, nas dez áreas.
- Contraste do texto nos três temas e altura mínima de toque no celular.
- Fluxo completo: criar variação, validar, salvar, testar no Backtesting, exportar e excluir.
- Download do aplicativo no celular: o zip baixado é comparado byte a byte com a pasta.
- Modo Backend local em três situações: sem servidor, com servidor de contrato e com respostas ruins.

## O que não foi testado

- Aparelho Android real e Termux. As larguras de celular e o toque foram emulados.
- Firefox, Safari e versões antigas do Chrome. A versão mínima no README vem dos recursos de CSS usados, não de um teste.
- Um backend real do INVEST AI: ele ainda não existe. O servidor de contrato em `tests/browser/servers.mjs` só devolve dados demonstrativos no formato planejado.
- Leitor de tela.
