# FinCore · Registro de contribuições de IA na versão oficial

## Política do DEV1

O edital (seção 3.1, p. 9) permite esclarecer conceitos, consultar exemplos e obter auxílio na construção da interface gráfica opcional. Exige que o candidato implemente e compreenda as regras de negócio do núcleo e registre todo uso de IA no relatório técnico.

## Contribuições registradas por área

O quadro resume o uso efetivo de IA dentro dos limites permitidos pelo edital (esclarecimento de conceitos, consulta de exemplos independentes e auxílio na construção da interface gráfica).

| Área | Procedência e escopo permitido |
| --- | --- |
| Arquitetura, conceitos e boas práticas | O ChatGPT e o Claude Code foram utilizados para esclarecer conceitos de Python, FastAPI, SQLite, arquitetura em camadas, Git, orientação a objetos e concorrência, além de fornecer exemplos didáticos independentes em domínios fictícios. |
| Interface gráfica | O Codex criou a interface de estudo e auxiliou em ajustes visuais e de responsividade das telas. O Claude Code apoiou na adaptação das telas, formulários, gráficos, HTML, CSS e JavaScript à API oficial. |
| Material de estudo (não incorporado) | Exemplos isolados de estudo gerados com apoio de IA permaneceram externos à entrega oficial, utilizados apenas como referência conceitual e de sintaxe. |

## Histórico inicial e consultas de conceitos e exemplos (ChatGPT)

O candidato relatou as consultas abaixo durante o desenvolvimento na branch `feature/code-challenge`:

| Etapa | Material consultado segundo o histórico disponível | Aplicação pelo candidato |
| --- | --- | --- |
| Preparação e planejamento | Esclarecimento de conceitos sobre ambiente Python, Git, estrutura em camadas, orientação a objetos e boas práticas, incluindo pedidos de exemplos didáticos independentes. | O candidato aplicou os conceitos estudados para estruturar os pacotes e a arquitetura em `app/`. |
| Persistência | Esclarecimento de conceitos sobre conexão SQLite, transações e modelagem relacional. | O candidato implementou a camada de persistência (`app/database/connection.py` e `app/database/schema.py`) com base nos conceitos estudados. |
| Concorrência e SQLite | Esclarecimento conceitual sobre bloqueios de escrita no SQLite e consulta a exemplo didático independente de escrita condicional. | O candidato utilizou o entendimento conceitual para implementar as regras de atualização, exclusão e tratamento de exceções no núcleo. |
| Exportações CSV e PDF (exemplo de estudo) | O arquivo `export_referencia.py` foi consultado como exemplo independente de estudo para manipulação de CSV e geração de PDF com ReportLab. | **Não incorporado** à entrega oficial (`app/services/export.py` permanece sem código gerado por IA). |

A referência de estudo contém interface gerada com auxílio do Codex, utilizada exclusivamente como base para a camada visual da aplicação.

## Apoio conceitual, exemplos independentes e interface (Claude Code)

As entradas abaixo registram, em ordem cronológica, as consultas conceituais, os exemplos didáticos independentes e o auxílio na interface gráfica realizados com o Claude Code na branch `feature/code-challenge`:

### 2026-12-11 · Conceitos de concorrência no SQLite e exemplos didáticos

* **Esclarecimento de conceitos (SQLite):** Explicação sobre o comportamento de bloqueio do SQLite no modo de journal padrão (diferença entre transações que realizam leitura antes da escrita e transações que iniciam diretamente com escrita).
* **Consulta de exemplos independentes:** Fornecimento de dois exemplos didáticos em domínios fictícios (cupons de desconto e agenda de manutenção) ilustrando boas práticas de estruturação de rotas, validação e organização de código, sem implementação das regras de negócio do FinCore.

### 2026-12-12 · Conceitos de tipagem, agregação e exemplos independentes

* **Esclarecimento de conceitos (FastAPI e SQLite):** Explicação sobre validação de parâmetros de query com Pydantic no FastAPI e sobre limites de precisão e estouro de inteiros (`integer overflow`) em agregações `SUM` do SQLite em comparação com a soma em inteiros nativos do Python.
* **Consulta de exemplos independentes:**
  * `exemplo_estoque.py` (domínio fictício de controle de estoque): demonstração de boas práticas de filtragem opcional em SQL, soma exata em `int` do Python e agrupamento com `itertools.groupby`.
  * `exemplo_csv_biblioteca.py` e `exemplo_pdf_biblioteca.py` (domínio fictício de multas de biblioteca): demonstração de sintaxe e boas práticas para formatação CSV (BOM UTF-8, separador `;`, CRLF e proteção contra injeção de fórmulas) e geração de PDF paginado com ReportLab.

### 2026-12-12 · Construção e adaptação da interface web

* **Origem do código da interface:** Os sete arquivos de `frontend/` foram baseados na interface de referência criada com o Codex e adaptados com auxílio do Claude Code para se integrarem aos contratos da API oficial:
  * `forms.js` e `fincore.svg`: mantidos da base visual.
  * `index.html`, `style.css`, `ui.js`, `views.js` e `app.js`: adaptados para consumir os endpoints e campos oficiais (`realized_income_cents`, `realized_expense_cents`, `realized_balance_cents`, `pending_income_cents`, `pending_expense_cents`, `projected_balance_cents`).
* **Ajustes realizados na interface:**
  * `views.js`: atualização dos indicadores, composição de despesas, tabela de relatórios e tabela mensal do fluxo de caixa, além de estados vazios e avisos de período longo.
  * `app.js`: montagem da evolução mensal do saldo via chamadas a `GET /cash-flow` com acúmulo em `BigInt` (limite de 36 meses), inclusão dos botões e da função de download para exportação CSV/PDF na tela de Relatórios e correção do link de acessibilidade "Ir para o conteúdo" para mover o foco sem recarregar a navegação.
  * `ui.js`, `index.html` e `style.css`: ajustes de rótulos, dicas acessíveis dos gráficos, identificação do ambiente e limpeza de elementos visuais do modo de demonstração.

## 2026-12-14 · Revisão e ajustes na interface gráfica (Codex)

* **Ajustes em HTML e JavaScript:** Padronização de comentários em `frontend/app.js` e ajuste de rótulos das telas em `frontend/index.html`.
* **Gráficos e responsividade:** Análise do comportamento visual do gráfico em intervalos longos e verificação da exibição e responsividade das nove telas (em três tamanhos: desktop, tablet e celular), da navegação lateral e do menu móvel.