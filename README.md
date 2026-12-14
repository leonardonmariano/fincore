# FinCore

Sistema de gestão financeira desenvolvido no contexto do desafio **DEV1 da CODE Jr. 2027.1**.

O FinCore oferece uma interface web integrada a uma API REST para gerenciamento de receitas, despesas, contas a pagar e receber, transações recorrentes e relatórios financeiros.

## Funcionalidades

* Gerenciamento de receitas e despesas.
* Cadastro, edição e exclusão de lançamentos.
* Controle de contas a pagar e receber.
* Identificação de contas vencidas.
* Liquidação e cancelamento de transações.
* Cadastro e geração de transações recorrentes.
* Fluxo de caixa realizado e projetado.
* Relatórios financeiros por período e categoria.
* Exportação de relatórios em CSV e PDF.
* Dashboard com indicadores financeiros.
* Interface web responsiva.
* Documentação interativa da API.

## Tecnologias utilizadas

| Tecnologia | Finalidade |
| --- | --- |
| Python 3.13 | Linguagem principal |
| FastAPI | Desenvolvimento da API REST |
| SQLite | Persistência de dados |
| Pydantic | Validação de dados |
| Uvicorn | Servidor ASGI |
| ReportLab | Geração dos relatórios em PDF |
| HTML5 | Estrutura da interface |
| CSS3 | Estilização e responsividade |
| JavaScript | Interatividade e integração com a API |
| Pytest | Testes automatizados |
| Playwright | Testes de interface |
| Docker | Containerização |
| GitHub Actions | Integração contínua |

## Requisitos

* Python 3.13.
* SQLite 3.37 ou superior, com suporte a tabelas STRICT.
* Git.
* Docker e Docker Compose (opcionais).

## Instalação e execução

A branch destinada ao desafio é `feature/code-challenge`.

Execute os comandos na raiz do projeto, que contém os diretórios `app/`, `frontend/` e o arquivo `requirements.txt`.

### Windows — PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Caso a ativação do ambiente virtual esteja bloqueada, utilize diretamente o interpretador localizado em `.\.venv\Scripts\python.exe`.

### Linux — Bash

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Endereços disponíveis

| Recurso | Endereço |
| --- | --- |
| Painel financeiro | http://127.0.0.1:8000/app/ |
| Swagger UI | http://127.0.0.1:8000/docs |
| ReDoc | http://127.0.0.1:8000/redoc |
| OpenAPI | http://127.0.0.1:8000/openapi.json |
| Health Check | http://127.0.0.1:8000/health |

## Banco de dados

Na primeira inicialização, o sistema cria automaticamente o arquivo `fincore.db` na raiz do projeto.

É possível definir um caminho alternativo por meio da variável de ambiente `FINCORE_DATABASE_PATH`.

Exemplo no PowerShell:

```powershell
$env:FINCORE_DATABASE_PATH = Join-Path $PWD 'outro-banco.db'
```

O diretório escolhido deve existir e possuir permissão de escrita.

O banco de dados utiliza tabelas STRICT, integridade referencial e transações para garantir a consistência das operações financeiras.

## Arquitetura

O FinCore utiliza uma arquitetura em camadas, com separação de responsabilidades entre interface, comunicação HTTP, regras de negócio e persistência de dados.

```text
FinCore/
├── app/
│   ├── database/
│   ├── repositories/
│   ├── routes/
│   ├── schemas/
│   ├── services/
│   └── main.py
├── frontend/
├── tests/
├── docs/
├── .github/
│   └── workflows/
├── Dockerfile
├── compose.yaml
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

### Responsabilidades das camadas

| Camada | Responsabilidade |
| --- | --- |
| Database | Inicialização do esquema e gerenciamento de conexões |
| Repositories | Consultas e operações de persistência |
| Services | Regras de negócio e processamento financeiro |
| Schemas | Validação e contratos de entrada e saída |
| Routes | Disponibilização dos endpoints REST |
| Frontend | Interface e interação com o usuário |
| Tests | Verificação automatizada do comportamento do sistema |

O fluxo principal de comunicação segue a estrutura:

```text
Frontend
    ↓
API REST
    ↓
Routes
    ↓
Services
    ↓
Repositories
    ↓
SQLite
```

## Endpoints da API

### Transações

| Método | Endpoint | Descrição |
| --- | --- | --- |
| POST | `/transactions` | Criar lançamento |
| GET | `/transactions` | Listar lançamentos |
| GET | `/transactions/{id}` | Consultar lançamento |
| PUT | `/transactions/{id}` | Atualizar lançamento |
| DELETE | `/transactions/{id}` | Excluir lançamento manual pendente |
| PATCH | `/transactions/{id}/settle` | Liquidar lançamento |
| PATCH | `/transactions/{id}/cancel` | Cancelar lançamento |

### Contas

| Método | Endpoint | Descrição |
| --- | --- | --- |
| GET | `/accounts/payable` | Contas a pagar |
| GET | `/accounts/receivable` | Contas a receber |
| GET | `/accounts/overdue` | Contas vencidas |
| GET | `/accounts/settled` | Contas liquidadas |

### Recorrências

| Método | Endpoint | Descrição |
| --- | --- | --- |
| POST | `/recurring` | Criar regra de recorrência |
| GET | `/recurring` | Listar regras |
| GET | `/recurring/{id}` | Consultar regra |
| PUT | `/recurring/{id}` | Atualizar regra |
| PATCH | `/recurring/{id}/deactivate` | Desativar regra |
| POST | `/recurring/generate` | Gerar parcelas recorrentes |

### Relatórios financeiros

| Método | Endpoint | Descrição |
| --- | --- | --- |
| GET | `/cash-flow` | Consultar fluxo de caixa |
| GET | `/reports` | Consultar relatório financeiro |
| GET | `/reports/export/csv` | Exportar relatório em CSV |
| GET | `/reports/export/pdf` | Exportar relatório em PDF |

As rotas de relatório recebem `start_date` e `end_date` (obrigatórios) e `category` (opcional).

A documentação completa dos parâmetros e contratos está disponível no Swagger UI.

## Regras de negócio

### Transações

* Receitas e despesas são cadastradas inicialmente como pendentes.
* Somente lançamentos pendentes podem ser editados.
* A exclusão exige que o lançamento seja manual e esteja pendente.
* Liquidação e cancelamento são permitidos somente para lançamentos pendentes.
* A liquidação exige uma data de efetivação.
* Uma conta está vencida quando permanece pendente após sua data de vencimento.

### Recorrências

* O cadastro de uma recorrência cria uma regra de geração.
* A geração de parcelas é executada explicitamente.
* Somente regras ativas e dentro de sua vigência são consideradas.
* Cada regra possui, no máximo, uma ocorrência por mês.
* A geração considera meses com diferentes quantidades de dias e anos bissextos.
* Quando o dia configurado não existe no mês, utiliza-se o último dia válido.

Exemplo de uma recorrência configurada para o dia 31:

| Competência | Vencimento |
| --- | --- |
| Janeiro de 2028 | 31/01/2028 |
| Fevereiro de 2028 | 29/02/2028 |
| Março de 2028 | 31/03/2028 |

### Relatórios financeiros

Os relatórios consideram os seguintes critérios:

* Transações liquidadas são contabilizadas pela data de liquidação.
* Transações pendentes são contabilizadas pela data de vencimento.
* Transações canceladas não integram os totais.
* Os limites inicial e final do período são inclusivos.
* O filtro por categoria utiliza correspondência exata.

**Saldo realizado:**

```text
Receitas recebidas - Despesas pagas
```

**Saldo projetado:**

```text
Saldo realizado + Valores a receber - Valores a pagar
```

### Precisão monetária

Os valores financeiros são representados em centavos inteiros, evitando problemas de precisão associados à utilização de números de ponto flutuante.

Exemplo:

| Valor monetário | amount_cents |
| --- | ---: |
| R\$ 19,90 | 1990 |
| R\$ 100,00 | 10000 |
| R\$ 1.234,56 | 123456 |

A API aceita valores positivos de até 2⁶³ − 1 centavos. As operações de consolidação utilizam inteiros Python.

### Validação de entradas

* As datas são aceitas somente como texto no formato `AAAA-MM-DD`, no corpo das requisições e nos parâmetros de consulta.
* Datas numéricas, datas com horário e outros formatos são rejeitados com HTTP 422.
* Descrições, categorias e o filtro de categoria não aceitam o caractere nulo (`\x00`).
* Espaços nas extremidades dos textos são removidos antes da validação.

## Tratamento de erros

| Código HTTP | Significado |
| --- | --- |
| 404 | Recurso não encontrado |
| 409 | Conflito com o estado do recurso |
| 422 | Dados de entrada inválidos |
| 500 | Erro interno |
| 503 | Indisponibilidade temporária do banco |

Em situações de bloqueio do SQLite, a API retorna HTTP 503 com o cabeçalho `Retry-After: 1`.

As operações de persistência utilizam transações, permitindo a reversão das alterações em caso de falha.

## Testes automatizados

O projeto utiliza Pytest para validação das regras de negócio, contratos da API e integração com o banco de dados.

Os testes de interface utilizam Playwright e Chromium.

### Instalação das dependências

```bash
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pip check
```

No Linux, caso seja necessário instalar as dependências de sistema do Chromium:

```bash
python -m playwright install --with-deps chromium
```

### Execução dos testes

```bash
python -m pytest -q -rs
```

Os testes utilizam bancos temporários e mecanismos de isolamento para impedir alterações no banco principal.

### Resultado da última validação

Validação local realizada em 14/12/2026:

| Indicador | Resultado |
| --- | ---: |
| Testes executados | 619 |
| Testes aprovados | 619 |
| Testes com falha | 0 |
| Testes ignorados | 0 |
| Taxa de aprovação | 100% |

| Grupo | Arquivos | Testes |
| --- | --- | ---: |
| Banco de dados | `test_connection.py`, `test_schema.py`, `test_database_config.py`, `test_isolation.py` | 47 |
| Transações e contas | `test_transactions_api.py`, `test_accounts_api.py` | 52 |
| Recorrências | `test_recurring_api.py`, `test_recurring_generation_api.py` | 69 |
| Relatórios e exportações | `test_reports_api.py`, `test_exports_api.py` | 62 |
| Validação de entradas | `test_input_validation.py` | 239 |
| Concorrência | `test_concurrency_api.py` | 92 |
| Interface | `test_interface_static.py`, `test_interface_browser.py` | 58 |

## Docker

O projeto disponibiliza configuração para execução em contêiner.

Para construir e iniciar o serviço:

```bash
docker compose up --build --detach --wait
```

Para consultar seu estado:

```bash
docker compose ps
```

Para encerrar o serviço:

```bash
docker compose down
```

O serviço utiliza a porta 8000, executa com usuário sem privilégios e mantém o banco em `/data/fincore.db`, utilizando o volume persistente `fincore-data`.

A utilização da opção `--volumes` durante a remoção dos contêineres também exclui os dados persistidos.

## Integração contínua

O workflow de integração contínua está localizado em:

```text
.github/workflows/ci.yml
```

A configuração contempla:

* Verificação das dependências.
* Execução dos testes automatizados.
* Testes de interface com Chromium.
* Verificação da imagem Docker.
* Validação da disponibilidade do serviço.
* Verificação da persistência dos dados.
* Controle de testes ignorados.

As configurações passaram pela validação estática. A execução em contêiner e no GitHub Actions permanece pendente de validação.

## Limitações e melhorias futuras

O FinCore foi projetado para execução local, considerando o escopo do desafio.

Entre as oportunidades de evolução estão:

* Autenticação e controle de acesso.
* Suporte a múltiplos usuários.
* Paginação das listagens.
* Migrações versionadas do banco de dados.
* Aprimoramento da visualização de períodos superiores a 36 meses.
* Evolução da infraestrutura para ambientes de produção.

## Documentação complementar

* [Guia de recorrências](docs/ORIENTACAO_RECORRENCIAS.md)
* [Roteiro do relatório técnico](docs/ROTEIRO_RELATORIO_TECNICO.md)
* [Registro de contribuições de IA e autoria](docs/CONTRIBUICOES_IA.md)

## Repositório

* Projeto: [FinCore](https://github.com/leonardonmariano/fincore)
* Branch do desafio: [feature/code-challenge](https://github.com/leonardonmariano/fincore/tree/feature/code-challenge)

---

**FinCore | DEV1 — CODE Jr. 2027.1**