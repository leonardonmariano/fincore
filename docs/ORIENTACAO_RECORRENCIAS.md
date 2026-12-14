# FinCore — Guia técnico do Módulo 3: Recorrências

> Documento técnico de apoio elaborado em 11/12/2026, com exemplos conceituais independentes utilizados como referência de estudo. O registro completo de autoria e consultas está em [CONTRIBUICOES_IA.md](CONTRIBUICOES_IA.md).

## Visão geral

Este documento descreve os contratos da API, as regras de negócio, a estratégia de persistência e os critérios de aceitação do módulo de recorrências.

### Registro de validação — 12/12/2026

Na validação registrada nessa data, o Módulo 3 estava funcionalmente concluído:

| Verificação | Resultado registrado |
| --- | ---: |
| Cadastro, consulta, atualização, desativação e reativação (`tests/test_recurring_api.py`) | 35 testes aprovados |
| Geração mensal (`tests/test_recurring_generation_api.py`) | 34 testes aprovados |
| Diagnóstico dos métodos `update`, `deactivate` e `find_active` do repositório `RecurringRepository` | 17/17 |

Os schemas `RecurringTransactionUpdate`, `RecurringGenerationRequest` e `RecurringGenerationResponse` já estavam disponíveis, assim como o handler HTTP 404 de `RecurringNotFoundError` em `app/main.py`.

Os resultados acima registram a validação daquela data, não uma nova execução dos testes.

---

## 1. Atualização e desativação

### 1.1 Contrato

| Método | Rota | Corpo | Sucesso | Erros |
| --- | --- | --- | --- | --- |
| `PUT` | `/recurring/{recurring_id}` | `RecurringTransactionUpdate` (todos os campos, `active` obrigatório) | `200` + `RecurringTransactionResponse` | `404` ID inexistente · `422` corpo ou ID inválido |
| `PATCH` | `/recurring/{recurring_id}/deactivate` | sem corpo | `200` + `RecurringTransactionResponse` com `active: false` | `404` ID inexistente · `422` ID inválido |

Regras de comportamento:

* A reativação ocorre por meio do campo `active` no `PUT`.
* A desativação é idempotente.
* Alterações na regra não modificam parcelas já geradas.
* Os contratos de cadastro, listagem e consulta por ID permanecem inalterados.

### 1.2 Integração entre as camadas

* No repositório, `update` e `deactivate` usam uma única instrução `UPDATE … RETURNING`. O retorno `None` indica ID inexistente. Desativar novamente devolve a mesma linha.
* **Serviço (`RecurringService`):** métodos `update(recurring_id, data)` e `deactivate(recurring_id)`. Quando o repositório devolve `None`, levantar `RecurringNotFoundError` com a mesma mensagem do `GET` (`"Recurring transaction {id} not found."`); caso contrário, converter a linha em `RecurringTransactionResponse`.
* As rotas validam o identificador com `RecurringId` e criam o repositório e o serviço dentro de `get_connection()`.
* **Atenção:** `RecurringTransactionResponse.active` não é `strict` porque o banco guarda `0/1`. A resposta não deve herdar de `RecurringTransactionUpdate`, cujo `active` é `strict`.

### 1.3 Critérios de aceitação (testes em `tests/test_recurring_api.py`, fixture `client`)

Os testes permanentes A1–A7 passaram. A4, A5, A6 e A7 também detectaram as quatro falhas introduzidas nos testes de mutação.

| \# | Cenário | Passos | Resultado esperado |
| --- | --- | --- | --- |
| A1 | Atualização bem-sucedida | criar; `PUT` com nova descrição, valor e dia, `active: true` | `200`; corpo = dados enviados + `id`; `GET /recurring/{id}` devolve o mesmo |
| A2 | ID inexistente | `PUT /recurring/999` com corpo válido; `PATCH /recurring/999/deactivate` | `404` e `{"detail": "Recurring transaction 999 not found."}` nos dois |
| A3 | Entrada inválida | `PUT` sem `active`; `active: "true"`; `due_day: 32`; `end_date` anterior a `start_date`; campo extra; ID `0` | `422` em todos; `GET` mostra a regra inalterada |
| A4 | Desativação repetida | `PATCH …/deactivate` duas vezes | `200` nas duas; corpos idênticos; `active: false` |
| A5 | Reativação | desativar; `PUT` com `active: true` | `200`; `active: true` |
| A6 | Listagem de desativadas | desativar; `GET /recurring` | a regra continua listada, com `active: false` |
| A7 | Preservação das parcelas | inserir uma parcela vinculada direto no banco temporário; `PUT` mudando valor e dia; `PATCH …/deactivate` | linha da parcela idêntica antes e depois |

Para isolar o cenário A7 da lógica de geração mensal, a parcela pode ser criada diretamente no banco temporário, utilizando o `database_path` disponibilizado pela fixture `client`:

```sql
INSERT INTO transactions (description, category, type, amount_cents,
    due_date, recurring_transaction_id, occurrence_month)
VALUES ('Mensalidade', 'Estudo', 'expense', 1990, '2028-01-31', 1, '2028-01-01');
```

### 1.4 Exemplo independente: cupons de desconto

Arquivo completo e executável (`python exemplo_cupons.py`). Mostra o encadeamento rota → serviço → repositório, o `404` por erro de domínio e a desativação idempotente.

```python
"""Exemplo independente: PUT de atualização e PATCH de desativação idempotente.

Domínio fictício (cupons de desconto). Não faz parte do FinCore.
Mostra o encadeamento rota -> serviço -> repositório e o tratamento de 404.

Execute com:  python exemplo_cupons.py
"""

import sqlite3
import tempfile

from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Path as PathParam, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field


DATABASE = Path(tempfile.mkdtemp()) / "cupons.db"


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Uma conexão = uma transação (commit no fim, rollback em erro)."""

    with closing(sqlite3.connect(DATABASE, autocommit=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.autocommit = False

        with connection:
            yield connection


# ----------------------------------------------------------------- schemas

class CouponUpdate(BaseModel):
    """PUT substitui todos os campos editáveis, inclusive active."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=20)
    percent: int = Field(ge=1, le=90, strict=True)
    active: bool = Field(strict=True)          # JSON true/false apenas


class CouponResponse(BaseModel):
    id: int
    code: str
    percent: int
    active: bool                               # sem strict: o banco guarda 0/1


# ------------------------------------------------------------- repositório

class CouponRepository:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def update(self, coupon_id: int, data: CouponUpdate) -> sqlite3.Row | None:
        return self.connection.execute("""
            UPDATE coupons
            SET code = ?, percent = ?, active = ?
            WHERE id = ?
            RETURNING *
        """, (data.code, data.percent, int(data.active), coupon_id)).fetchone()

    def deactivate(self, coupon_id: int) -> sqlite3.Row | None:
        return self.connection.execute("""
            UPDATE coupons
            SET active = 0
            WHERE id = ?
            RETURNING *
        """, (coupon_id,)).fetchone()


# ----------------------------------------------------------------- serviço

class CouponNotFoundError(Exception):
    """Erro de domínio: o ID não existe."""


class CouponService:
    def __init__(self, repository: CouponRepository):
        self.repository = repository

    def update(self, coupon_id: int, data: CouponUpdate) -> CouponResponse:
        return self._to_response(coupon_id, self.repository.update(coupon_id, data))

    def deactivate(self, coupon_id: int) -> CouponResponse:
        # Idempotente: já inativo continua inativo e devolve 200.
        return self._to_response(coupon_id, self.repository.deactivate(coupon_id))

    @staticmethod
    def _to_response(coupon_id: int, row: sqlite3.Row | None) -> CouponResponse:
        if row is None:
            raise CouponNotFoundError(f"Coupon {coupon_id} not found.")

        return CouponResponse.model_validate(dict(row))


# ------------------------------------------------------------------- rotas

app = FastAPI()

CouponId = Annotated[int, PathParam(gt=0, le=2**63 - 1)]


@app.exception_handler(CouponNotFoundError)
async def coupon_not_found(request: Request, exc: CouponNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.put("/coupons/{coupon_id}", response_model=CouponResponse)
def update_coupon(coupon_id: CouponId, data: CouponUpdate) -> CouponResponse:
    with get_connection() as connection:
        return CouponService(CouponRepository(connection)).update(coupon_id, data)


@app.patch("/coupons/{coupon_id}/deactivate", response_model=CouponResponse)
def deactivate_coupon(coupon_id: CouponId) -> CouponResponse:
    with get_connection() as connection:
        return CouponService(CouponRepository(connection)).deactivate(coupon_id)


# ------------------------------------------------------- demonstração/teste

if __name__ == "__main__":
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE coupons (
                id INTEGER PRIMARY KEY,
                code TEXT NOT NULL,
                percent INTEGER NOT NULL,
                active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
            ) STRICT
        """)
        connection.execute("INSERT INTO coupons (code, percent) VALUES ('BEMVINDO', 10)")

    api = TestClient(app)
    body = {"code": "BEMVINDO", "percent": 15, "active": True}

    response = api.put("/coupons/1", json=body)
    assert response.status_code == 200 and response.json()["percent"] == 15

    assert api.put("/coupons/99", json=body).status_code == 404
    assert api.put("/coupons/1", json={**body, "active": "sim"}).status_code == 422
    assert api.put("/coupons/1", json={"code": "X", "percent": 15}).status_code == 422

    first = api.patch("/coupons/1/deactivate")
    second = api.patch("/coupons/1/deactivate")
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() and first.json()["active"] is False

    assert api.patch("/coupons/99/deactivate").status_code == 404

    reactivated = api.put("/coupons/1", json=body)
    assert reactivated.json()["active"] is True

    print("exemplo_cupons: todos os cenários passaram")
```

---

## 2. Geração mensal

### 2.1 Regras de geração

| Tema | Decisão |
| --- | --- |
| Resposta | `200` nas execuções bem-sucedidas, inclusive com `generated_count = 0` |
| Concorrência | reservar a escrita **antes** de ler as regras ativas |
| Atomicidade | uma única transação (`get_connection`); qualquer exceção desfaz tudo |
| Duplicidade | chave `UNIQUE (recurring_transaction_id, occurrence_month)` + `ON CONFLICT DO NOTHING` |
| Calendário | vencimento = `min(due_day, último dia do mês)`; bissextos via `calendar.monthrange` |
| Parcelas existentes | nunca alteradas pela geração nem por mudanças na regra |

### 2.2 Como reservar a escrita com `autocommit=False`

`get_connection` executa o `PRAGMA foreign_keys` em modo autocommit e só então define `autocommit = False`. Nesse momento o `sqlite3` abre implicitamente um `BEGIN` **deferred**: a conexão já chega à rota com `in_transaction = True`, mas ainda sem lock. Por isso:

* `BEGIN IMMEDIATE` não pode ser usado: falha com `cannot start a transaction within a transaction` (verificado).
* `isolation_level="IMMEDIATE"` (modo legado) não resolve: o `BEGIN` só seria emitido antes do primeiro `INSERT`, depois da leitura.
* Mudar `get_connection` afetaria todos os módulos sem necessidade.
* **Solução adotada:** a primeira instrução da transação é uma escrita sem efeito, `UPDATE recurring_transactions SET active = active WHERE 0`. Ela não altera linhas, mas obtém o lock `RESERVED`; se outra escrita estiver em andamento, espera até o `timeout=5` de `get_connection`. Só depois as regras ativas são lidas.

Evidência (20 rodadas de duas gerações simultâneas, banco temporário, `get_connection` real):

| Estratégia | Resultado |
| --- | --- |
| lê e depois escreve | 20/20: uma requisição com `SQLITE_BUSY` imediato (`503`), outra com 3 parcelas |
| reserva antes da leitura | 20/20: as duas concluem (3 e 0 geradas), 3 parcelas no banco |

Condição: a reserva precisa ser a **primeira instrução executada na conexão** dentro da rota. Se o timeout for excedido, o `sqlite3.OperationalError` (BUSY) segue para o handler existente e vira `503` com `Retry-After`.

### 2.3 Contratos dos arquivos envolvidos

**`app/schemas/recurring.py`** · sem alteração.

| Schema | Contrato |
| --- | --- |
| `RecurringGenerationRequest` | `start_date`, `end_date` (`date`, inclusivos); campos extras proibidos; `end_date < start_date` → `422` |
| `RecurringGenerationResponse` | `generated_count ≥ 0`, `skipped_count ≥ 0`, `transactions: list[TransactionResponse]`; invariante `generated_count == len(transactions)` |

**Repositório** · `app/repositories/recurring.py`

| Método | Contrato |
| --- | --- |
| `reserve_write(self) -> None` | executa a escrita sem efeito da seção 2.2; não devolve nada; deve ser a primeira instrução da transação |
| `create_occurrence(self, recurring: sqlite3.Row, due_date: date, occurrence_month: date) -> sqlite3.Row \| None` | `INSERT INTO transactions` com `description`, `category`, `type`, `amount_cents` da regra, `due_date`, `recurring_transaction_id = recurring["id"]` e `occurrence_month` (datas em ISO); `ON CONFLICT (recurring_transaction_id, occurrence_month) DO NOTHING RETURNING *`; devolve a linha criada ou `None` se o mês já existia |
| `find_active(self) -> list[sqlite3.Row]` | já existente: regras com `active = 1`, por `id` |

**Serviço** · `app/services/recurring.py`

| Elemento | Contrato |
| --- | --- |
| `generate(self, data: RecurringGenerationRequest) -> RecurringGenerationResponse` | 1) `reserve_write()`; 2) `find_active()`; 3) para cada regra, calcula a janela efetiva; 4) para cada mês da janela, calcula o vencimento e, se estiver na janela, chama `create_occurrence`; 5) linha → `TransactionResponse` na lista; `None` → `skipped_count += 1`; 6) devolve a resposta. Não captura exceções. |
| janela efetiva | `[max(data.start_date, regra.start_date), min(data.end_date, regra.end_date ou data.end_date)]`; vazia se início > fim (a regra não gera nem conta como ignorada) |
| meses da janela | do mês do início ao mês do fim, inclusive, atravessando a virada de ano |
| vencimento do mês | `date(ano, mês, min(due_day, calendar.monthrange(ano, mês)[1]))`; só vale se estiver dentro da janela efetiva |
| `occurrence_month` | `date(ano, mês, 1)` |
| conversão | as linhas do banco trazem datas como texto ISO: usar `date.fromisoformat` antes de comparar |
| ordem da lista | regras por `id`; dentro de cada regra, meses em ordem crescente |

**Rota de geração** · `app/routes/recurring.py`

| Rota | Contrato |
| --- | --- |
| `POST /recurring/generate` | corpo `RecurringGenerationRequest`; `response_model=RecurringGenerationResponse`; `status_code=200`; abre `get_connection()`, monta repositório e serviço e chama `generate` sem executar nada antes. Não conflita com `POST /recurring` nem com as rotas `/{recurring_id}` (o roteamento escolhe a rota que casa caminho **e** método). |

**`app/main.py`** · sem alteração (handlers de `RecurringNotFoundError` e `sqlite3.Error` já cobrem os casos).

Os 34 testes de `tests/test_recurring_generation_api.py` usam as fixtures `api_client` e `temp_database` de `tests/conftest.py`. Os casos G10 e G11 dependem dos nomes `create_occurrence` e `find_active` do contrato acima.

### 2.4 Critérios de aceitação G1–G12

Regra base: dia 31, de `2028-01-01` a `2028-03-31`, 1.990 centavos, despesa. Período base: `2028-01-01` a `2028-03-31`.

| \# | Cenário | Resultado esperado |
| --- | --- | --- |
| G1 | Primeira execução | `200`; `generated_count = 3`, `skipped_count = 0`; vencimentos `2028-01-31`, `2028-02-29`, `2028-03-31`; `occurrence_month` `2028-01-01`, `2028-02-01`, `2028-03-01`; todas `pending`, 1.990 centavos, `recurring_transaction_id` = ID da regra, sem `settlement_date` |
| G2 | Segunda execução, mesmo período | `200`; `generated_count = 0`, `skipped_count = 3`, `transactions = []`; banco com 3 parcelas |
| G3 | Meses curtos e bissextos | regra dia 31 gerada em fev/2027 → `2027-02-28`; em abr/2028 → `2028-04-30`; regra dia 29 gerada em fev/2100 (secular, não bissexto) → `2100-02-28` |
| G4 | Período maior que a vigência (`2027-11-01`–`2028-06-30`) | só as 3 parcelas da vigência |
| G5 | Período parcial (`2028-02-01`–`2028-02-29`) e depois o período base | 1ª: 1 gerada, 0 ignoradas; 2ª: 2 geradas, 1 ignorada |
| G6 | Regra desativada | gerar, desativar, gerar de novo: 2ª execução com `0`/`0`; as 3 parcelas continuam iguais |
| G7 | Regra sem `end_date`, período `2028-01-01`–`2028-06-30` | 6 parcelas |
| G8 | Bordas da vigência: regra dia 10 de `2028-01-15` a `2028-03-05`, período base | só `2028-02-10` (janeiro antes do início, março depois do fim) |
| G9 | Período inválido (invertido, campo ausente ou extra) | `422`; nenhuma parcela gravada |
| G10 | Falha no meio (`monkeypatch` em `RecurringRepository.create_occurrence` que lança na 2ª chamada) | exceção propagada (`pytest.raises`); nenhuma parcela gravada |
| G11 | Duas requisições simultâneas para o período base (`Barrier` + `ThreadPoolExecutor`, como em `test_concurrent_settlement`) | ambas `200`; `generated_count` `{3, 0}`; `skipped_count` `{0, 3}`; banco com exatamente 3 parcelas |
| G12 | Mudança na regra depois da geração | `PUT` com `due_day = 10` e 2.490 centavos, depois gerar o período base: `0` geradas, `3` ignoradas, parcelas inalteradas; `DELETE /transactions/{id}` de uma parcela → `409` |

Critérios extras cobertos pelo mesmo arquivo:

* passagem de dezembro para janeiro (`2027-12-31`, `2028-01-31`, `2028-02-29`);
* último mês suportado pelo Python (`9999-11-30` e `9999-12-31`, sem tentar construir uma data no ano 10000);
* receitas recorrentes, com dados copiados da regra e ordem da resposta (regra por `id`, depois mês);
* período sem regras ou fora da vigência (`200` com `0`/`0`);
* vencimento fora do período pedido.

**Limitação conhecida: intervalo de geração sem limite nesta etapa.** O pedido não limita o tamanho do período. Um intervalo de séculos, como `0001-01-01` a `9999-12-31`, geraria cerca de 120 mil parcelas por regra ativa, numa única transação que mantém o banco reservado para escrita durante toda a geração. Se for necessário, o limite deve ser uma validação explícita do `RecurringGenerationRequest` com o seu próprio critério de aceitação.

### 2.5 Exemplo independente: agenda mensal de manutenção

Arquivo completo e executável (`python exemplo_agenda_mensal.py`). Mostra a iteração mês a mês, o último dia válido, anos bissextos, a inserção idempotente com contagem de ignoradas e o rollback de tudo ou nada. Não trata vigência, regras ativas nem o formato de resposta do FinCore.

```python
"""Exemplo independente: agenda mensal sem duplicidade.

Domínio fictício (manutenção preventiva de equipamentos). Não faz parte do FinCore.
Mostra: iteração mês a mês, último dia válido do mês, anos bissextos,
inserção idempotente com UNIQUE + ON CONFLICT e rollback de tudo ou nada.

Execute com:  python exemplo_agenda_mensal.py
"""

import calendar
import sqlite3

from collections.abc import Iterator
from contextlib import closing
from datetime import date


def months_between(first: date, last: date) -> Iterator[tuple[int, int]]:
    """(ano, mês) do mês de `first` até o mês de `last`, inclusive."""

    year, month = first.year, first.month

    while (year, month) <= (last.year, last.month):
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def scheduled_day(year: int, month: int, preferred_day: int) -> date:
    """Dia preferido, ou o último dia do mês quando ele não existe."""

    last_day = calendar.monthrange(year, month)[1]   # trata bissextos

    return date(year, month, min(preferred_day, last_day))


def schedule(
    connection: sqlite3.Connection,
    equipment_id: int,
    preferred_day: int,
    first: date,
    last: date,
) -> tuple[list[str], int]:
    """Agenda manutenções no intervalo [first, last]; devolve (criadas, ignoradas)."""

    created: list[str] = []
    skipped = 0

    for year, month in months_between(first, last):
        day = scheduled_day(year, month, preferred_day)

        if not first <= day <= last:                 # fora do intervalo pedido
            continue

        row = connection.execute("""
            INSERT INTO maintenance (equipment_id, month, day)
            VALUES (?, ?, ?)
            ON CONFLICT (equipment_id, month) DO NOTHING
            RETURNING day
        """, (equipment_id, date(year, month, 1).isoformat(), day.isoformat())).fetchone()

        if row is None:                              # já existia: conflito ignorado
            skipped += 1
        else:
            created.append(row[0])

    return created, skipped


if __name__ == "__main__":
    with closing(sqlite3.connect(":memory:", autocommit=False)) as connection:
        connection.execute("""
            CREATE TABLE maintenance (
                equipment_id INTEGER NOT NULL,
                month TEXT NOT NULL,
                day TEXT NOT NULL,
                UNIQUE (equipment_id, month)
            ) STRICT
        """)

        first, last = date(2028, 1, 1), date(2028, 3, 31)

        with connection:
            result = schedule(connection, 7, 31, first, last)
        assert result == (["2028-01-31", "2028-02-29", "2028-03-31"], 0), result

        with connection:
            result = schedule(connection, 7, 31, first, last)
        assert result == ([], 3), result

        assert scheduled_day(2027, 2, 30) == date(2027, 2, 28)   # ano comum
        assert scheduled_day(2100, 2, 29) == date(2100, 2, 28)   # secular não bissexto
        assert scheduled_day(2000, 2, 30) == date(2000, 2, 29)   # divisível por 400
        assert scheduled_day(2028, 4, 31) == date(2028, 4, 30)   # mês de 30 dias

        # Intervalo que começa depois do dia agendado do mês: janeiro fica de fora.
        with connection:
            result = schedule(connection, 8, 10, date(2028, 1, 15), date(2028, 2, 20))
        assert result == (["2028-02-10"], 0), result

        # Tudo ou nada: um erro no meio desfaz o que já tinha sido inserido.
        count = connection.execute("SELECT COUNT(*) FROM maintenance").fetchone()[0]
        try:
            with connection:
                schedule(connection, 9, 5, date(2028, 1, 1), date(2028, 6, 30))
                raise RuntimeError("falha simulada depois das inserções")
        except RuntimeError:
            pass
        assert connection.execute("SELECT COUNT(*) FROM maintenance").fetchone()[0] == count

    print("exemplo_agenda_mensal: todos os cenários passaram")
```

---

## 3. Verificação do módulo

Na raiz do projeto, com as [dependências de teste](../README.md#testes-automatizados) instaladas, execute:

```bash
python -m pytest -q tests/test_recurring_api.py tests/test_recurring_generation_api.py
```