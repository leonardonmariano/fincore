# FinCore — Roteiro do relatório técnico

> Guia de preparação do relatório técnico do desafio DEV1 da CODE Jr. 2027.1. Material de apoio de 12/12/2026, com indicadores atualizados em 14/12/2026, após a conclusão das exportações e das validações de entrada. O roteiro não substitui o relatório final nem o edital original.

## Orientações de preenchimento

1. Consulte o **edital original** para confirmar o formato, a extensão, o local de entrega, as seções obrigatórias, a identificação e as regras de autoria. Os requisitos deste roteiro foram transcritos pelo candidato; o edital original não estava disponível no projeto.
2. Escreva o relatório num arquivo próprio, por exemplo `docs/RELATORIO_TECNICO.md`.
3. Em cada seção, descreva suas experiências com suas próprias palavras e sustente as afirmações com evidências verificáveis: arquivos, testes, rotas ou resultados de execução.
4. Centralize na seção 10 a declaração de autoria e o registro do uso permitido de inteligência artificial (esclarecimento de conceitos, consulta de exemplos e construção da interface gráfica), conforme as regras do desafio.
5. Antes da entrega, confira os resultados e execute os comandos citados em ambiente isolado, garantindo que os números correspondam à versão efetivamente entregue.

---

## 1. Problema proposto

**Responda:**

* Que problema o FinCore resolve e para quem?
* Por que separar o que já foi pago ou recebido do que ainda vai acontecer?
* O que torna um sistema financeiro diferente de um CRUD comum? Pense em precisão, datas e estados.

**Requisitos obrigatórios transcritos do edital:**

* CRUD de receitas e despesas;
* contas a pagar e a receber;
* transações recorrentes mensais, com geração por período sem duplicidade e tratamento de meses com menos dias;
* fluxo de caixa e relatórios por período e categoria, com saldo realizado, valores pendentes e saldo projetado;
* distinção entre vencimento e liquidação;
* precisão monetária;
* validação de entradas;
* arquitetura em camadas e tratamento consistente de exceções;
* relatório técnico, repositório público e Pull Request de `feature/code-challenge` para `main`.

**Diferenciais transcritos:** interface gráfica, Docker, testes automatizados, Swagger, exportações CSV/PDF e CI/CD.

---

## 2. Interpretação dos requisitos

**Responda:**

* Como você entendeu cada requisito? Onde o edital deixava margem para escolhas?
* Quais decisões decorreram do edital e quais exigiram interpretação?

**Matriz de rastreabilidade: requisito → implementação → evidência → situação**

Os estados e números abaixo são registros da revisão de 14/12/2026. Atualize-os apenas após validar a versão oficial destinada à entrega.

| Requisito | Como está implementado | Evidência | Situação |
| --- | --- | --- | --- |
| CRUD de receitas e despesas | `/transactions` aceita `income` e `expense`. A edição exige pendência e a exclusão também exige lançamento manual. | `tests/test_transactions_api.py` (25) | concluído |
| Contas a pagar e a receber | `/accounts/payable`, `/receivable`, `/overdue` e `/settled`; liquidação e cancelamento | `tests/test_accounts_api.py` (27) | concluído |
| Recorrências mensais | `/recurring`: cadastro, consulta, edição e desativação | `tests/test_recurring_api.py` (35) | concluído |
| Geração sem duplicidade | `POST /recurring/generate`; restrição `UNIQUE (recurring_transaction_id, occurrence_month)` | `tests/test_recurring_generation_api.py` (34) | concluído |
| Meses com menos dias | vencimento = menor valor entre o dia configurado e o último dia do mês (`calendar.monthrange`) | mesmos testes de geração | concluído |
| Fluxo de caixa e relatórios | `GET /cash-flow` e `GET /reports`, com período e categoria exata | `tests/test_reports_api.py` (33) | concluído |
| Realizado × pendente × projetado | realizado pela data de liquidação; pendente pelo vencimento; canceladas excluídas; projetado = realizado + a receber − a pagar | `app/services/report.py`, testes de relatórios | concluído |
| Vencimento × liquidação | campos `due_date` e `settlement_date`; cada valor do relatório usa a data correspondente | testes de contas e relatórios | concluído |
| Precisão monetária | centavos inteiros, até $2^{63} - 1$ por lançamento; somas com inteiros do Python | testes de relatórios e exportações | concluído |
| Validação de entradas | Pydantic (`422`): datas apenas como texto `AAAA-MM-DD`, sem números nem horário; textos e filtro de categoria sem caractere nulo. No SQLite: `CHECK`, `STRICT` e chaves estrangeiras. | `tests/test_input_validation.py` (239), `tests/test_schema.py` (31) e testes das rotas | concluído |
| Camadas | `routes/` → `services/` → `repositories/` → `database/`, com `schemas/` | estrutura de `app/` | concluído |
| Exceções consistentes | tratadores em `app/main.py`: `404`, `409`, `503` com `Retry-After`, `500` sem detalhes | `tests/test_concurrency_api.py` (92) | concluído |
| Relatório técnico | elaboração pelo candidato | relatório final | **pendente** |
| Repositório público | [FinCore no GitHub](https://github.com/leonardonmariano/fincore) | consulta ao GitHub em 14/12/2026 | público |
| Pull Request para `main` | — | — | **pendente** |
| Interface gráfica | `frontend/`, servida em `/app/`, nove telas | `tests/test_interface_*.py` (58) | concluído |
| Swagger | `/docs`, gerado pelo FastAPI | — | concluído |
| Testes automatizados | 619 testes | `python -m pytest` | 619 aprovados, nenhuma falha e nenhum ignorado |
| Docker | `Dockerfile`, `compose.yaml` | validação estática | **execução pendente de validação** |
| Exportações CSV/PDF | `GET /reports/export/csv` e `/pdf`, botões na tela de Relatórios; CSV com neutralização de fórmulas e PDF com ReportLab | `app/services/export.py`, `tests/test_exports_api.py` (29) | concluído |
| CI/CD | CI em `.github/workflows/ci.yml`; não há etapa de implantação (CD) | validação estática | **execução da CI pendente de validação** |

---

## 3. Arquitetura

**Responda:**

* Por que organizar em camadas? O que cada camada pode e não pode fazer?
* Descreva, com suas palavras, o caminho de uma requisição. Sugestão: `PATCH /transactions/{id}/settle`, da rota até o SQL e de volta, incluindo os casos `404` e `409`.
* Por que SQLite? Quais são os limites dessa escolha?

**Fatos de apoio:**

* `app/main.py`:
  * cria a aplicação;
  * inicializa o schema no `lifespan`;
  * registra os routers e monta a interface em `/app`;
  * converte as exceções em respostas HTTP.
* `app/database/connection.py`:
  * `get_connection` abre uma conexão por operação, ativa as chaves estrangeiras e confirma ou desfaz a transação;
  * `FINCORE_DATABASE_PATH` escolhe o arquivo do banco.
* Consulte a [descrição das camadas](../README.md#arquitetura) e trace o percurso de uma requisição no código.

---

## 4. Decisões técnicas

Descreva a motivação, as alternativas consideradas, os benefícios e as limitações de cada decisão. Identifique sua implementação e os conceitos ou exemplos consultados, remetendo à declaração da seção 10 quando necessário.

| Decisão observável no código | Onde |
| --- | --- |
| FastAPI com Pydantic para rotas, validação e Swagger | `app/routes/`, `app/schemas/` |
| SQL parametrizado, sem ORM | `app/repositories/` |
| Valores em centavos inteiros, nunca `float` | schemas e serviços |
| Escrita condicional no mesmo comando (`UPDATE … WHERE status = 'pending'`) para evitar corrida entre editar, excluir e liquidar | `app/repositories/transaction.py`, `app/repositories/account.py` |
| `503` com `Retry-After: 1` para banco ocupado; `500` genérico sem detalhes internos | `app/main.py` |
| Restrições no banco (`CHECK`, `STRICT`, `FOREIGN KEY`, `UNIQUE`) além da validação da API | `app/database/schema.py` |
| Reserva de escrita no início da geração mensal (`UPDATE … WHERE 0`), porque a conexão abre uma transação adiada | `app/repositories/recurring.py` e `docs/ORIENTACAO_RECORRENCIAS.md` §2.2 |
| Somas em Python, porque o `SUM` do SQLite estoura acima de $2^{63} - 1$ | `app/services/report.py` |
| Datas validadas antes da conversão (`BeforeValidator`) e textos sem caractere nulo (`AfterValidator`), em tipos reutilizados pelos schemas e rotas | `app/schemas/transaction.py` |
| Exportações a partir do relatório já calculado, sem nova consulta ao banco | `app/services/export.py` |
| Banco configurável por variável de ambiente | `app/database/connection.py` |
| Dependências de execução separadas das de desenvolvimento | `requirements.txt`, `requirements-dev.txt` |
| Interface sem framework, servida pela própria API | `frontend/`, `app/main.py` |

---

## 5. Regras financeiras

**Responda:**

* Explique cada regra e o motivo dela, sem olhar o código.
* Refaça à mão o exemplo abaixo e explique por que dois lançamentos não entram no período.

**Regras implementadas:**

* Uma transação nasce `pending` e só pode ser liquidada ou cancelada uma vez. Depois disso, não pode mais ser editada nem excluída.
* Uma conta está atrasada quando está pendente e vence antes da data de referência (padrão: a data do servidor).
* Uma recorrência gera no máximo uma transação por mês, só enquanto está ativa e dentro da vigência. O dia 31 vira o último dia de meses mais curtos.
* Nos relatórios:
  * o **realizado** conta as liquidadas pela data de liquidação;
  * o **pendente** conta as pendentes pela data de vencimento;
  * as **canceladas** nunca entram.

**Exemplo verificável** (dados usados em `tests/test_exports_api.py`, período 01/12/2026 a 31/12/2026):

| Lançamento | Tipo | Valor | Situação |
| --- | --- | --- | --- |
| Bônus | receita | 2.000,00 | liquidado em 20/11/2026 |
| Salário | receita | 5.000,00 | liquidado em 05/12/2026 |
| Aluguel | despesa | 1.800,00 | liquidado em 10/12/2026 |
| Energia | despesa | 250,00 | pendente, vence em 08/12/2026 |
| Internet | despesa | 120,00 | pendente, vence em 20/12/2026 |
| Consultoria | receita | 900,00 | pendente, vence em 18/12/2026 |
| Mercado | despesa | 450,00 | cancelado |

Resultado esperado de `/reports` para o período:

| Recebido | Pago | Saldo realizado | A receber | A pagar | Saldo projetado |
| --- | --- | --- | --- | --- | --- |
| 5.000,00 | 1.800,00 | 3.200,00 | 900,00 | 370,00 | 3.730,00 |

---

## 6. Dificuldades encontradas

**Escreva apenas o que você viveu.** Para cada dificuldade, conte:

* como ela apareceu;
* o que você entendeu do problema;
* como foi resolvida a partir dos conceitos estudados;
* o que você aprendeu.

**Episódios registrados no projeto**, que podem servir de lembrete:

* os testes da referência de estudo eram coletados junto com a suíte oficial (resolvido em `pytest.ini`);
* a configuração de versão do `httpx` no cliente de testes;
* a corrida entre editar ou excluir e liquidar a mesma transação;
* o estouro do `SUM` do SQLite com valores muito altos;
* garantir que duas gerações mensais simultâneas não dupliquem lançamentos;
* os meses com menos dias;
* a indisponibilidade do Docker no computador de desenvolvimento para validar o contêiner;
* datas numéricas e com horário aceitas silenciosamente, e o erro 500 com descrição formada apenas por caractere nulo (o `CHECK` do SQLite recusava, mas a API não);
* o modo `strict=True` do Pydantic, que rejeitava também datas válidas enviadas como texto.

---

## 7. Testes

**Responda:**

* Qual é a estratégia de testes e por que cada teste usa um banco temporário?
* Quais testes você escreveu e quais revisou? Que falhas eles detectam?
* Quais foram as causas das 22 falhas registradas antes da conclusão das exportações, e como foram resolvidas?
* O que os testes de validação de entrada garantem sobre registros já gravados após uma requisição inválida?
* Esteja pronto para executar `python -m pytest` ao vivo e explicar um teste de cada grupo.

**Fatos de apoio:**

* **Resultado atual (versão oficial, 14/12/2026):** 619 testes, 619 aprovados, nenhuma falha e nenhum ignorado. Desse total, 239 são de validação de entrada (`tests/test_input_validation.py`).
* **Registro anterior, no mesmo dia:** 380 testes, 358 aprovados e 22 falhas, todas ligadas às exportações ainda não implementadas (21 em `test_exports_api.py` e 1 em `test_interface_browser.py`). Não substitua esses números por resultados da referência de estudos.
* **Proteção do banco principal:** a fixture `api_client` (`tests/conftest.py`) redireciona todas as conexões para um banco temporário, e uma guarda faz o teste falhar se algo tentar abrir `fincore.db`.
* **Tipos de teste:**
  * API, pelo cliente de testes;
  * integridade do schema;
  * concorrência com threads e bloqueios reais do SQLite;
  * interface no Chromium (Playwright);
  * verificação estática da interface.

---

## 8. Melhorias futuras

Escolha as que você defenderia e explique a prioridade. As sugestões abaixo vêm das limitações registradas no `README.md`:

* executar o contêiner e o workflow, e acrescentar uma etapa de implantação (CD);
* autenticação e separação de dados por usuário;
* paginação e filtros nas listagens;
* migrações versionadas do schema;
* outras periodicidades de recorrência;
* série diária no fluxo de caixa;
* outro banco de dados para uso concorrente intenso.

---

## 9. Conclusão

**Responda:**

* O que foi entregue, o que ficou pendente e por quê?
* O que você domina hoje que não dominava no início?
* Como os estudos e os exemplos consultados contribuíram para seu aprendizado?

---

## 10. Autoria e contribuições de inteligência artificial

Conforme a exigência registrada neste roteiro (edital do DEV1, seção 3.1, p. 9), o relatório deve declarar **todo uso de IA**, respeitando os limites permitidos: esclarecimento de conceitos, consulta de exemplos independentes e apoio na construção da interface gráfica. Utilize o [registro de contribuições e autoria](CONTRIBUICOES_IA.md) como base.

* Quais ferramentas foram usadas e com qual finalidade dentro dos critérios permitidos?
* Como você utilizou a IA para esclarecer conceitos (Python, FastAPI, SQLite, arquitetura em camadas, Git, concorrência) e consultar exemplos independentes em domínios fictícios?
* Como a IA auxiliou na construção e adaptação da interface gráfica (`frontend/`: telas, formulários, gráficos, HTML, CSS e JavaScript)?
* Como você aplicou os conceitos estudados para implementar e validar as regras de negócio do núcleo financeiro?

Confira se a declaração corresponde fielmente à versão entregue e ao registro em `docs/CONTRIBUICOES_IA.md`. Atualize o relatório e o registro se houver mudanças.
