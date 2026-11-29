"""Ask the ledger: only single read queries get through, a failed query gets one repair, and results keep ClickHouse's statistics."""

import httpx
import pytest

from auditclue import ask, config, warehouse


@pytest.mark.parametrize("text, sql", [
    ("SELECT 1", "SELECT 1"),
    ("```sql\nSELECT count() FROM entries;\n```", "SELECT count() FROM entries"),
    ("with t AS (SELECT 1) SELECT * FROM t", "with t AS (SELECT 1) SELECT * FROM t"),
])
def test_clean_sql_keeps_one_read_query(text, sql):
    assert ask.clean_sql(text) == sql


@pytest.mark.parametrize("text", ["DROP TABLE ledger", "INSERT INTO ledger VALUES (1)", "SELECT 1; DROP TABLE ledger", "Sure, here it is"])
def test_clean_sql_refuses_anything_else(text):
    with pytest.raises(ask.AskError, match="read-only"):
        ask.clean_sql(text)


@pytest.fixture
def model(monkeypatch):
    # Gemini stand-in: answers with the queued SQL, one per call, and records the prompts.
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test")
    prompts, answers = [], []

    def generate(prompt, model=None):
        prompts.append(prompt)
        return answers.pop(0)
    monkeypatch.setattr(ask, "generate", generate)
    return prompts, answers


def test_answer_carries_the_query_and_clickhouse_statistics(model, monkeypatch):
    prompts, answers = model
    answers.append("SELECT 1 AS one")
    monkeypatch.setattr(warehouse, "query", lambda sql: {"columns": ["one"], "rows": [[1]], "rows_read": 1077766, "elapsed_ms": 8.4})
    result = ask.ask("  how   many? ")
    assert result == {"question": "how many?", "sql": "SELECT 1 AS one", "columns": ["one"], "rows": [[1]], "rows_read": 1077766, "elapsed_ms": 8.4}
    assert "Examples:" in prompts[0] and "dataset = '" in prompts[0]


def test_a_failed_query_gets_one_repair_with_the_error(model, monkeypatch):
    prompts, answers = model
    answers += ["SELECT broken", "SELECT fixed"]

    def query(sql):
        if sql == "SELECT broken":
            raise warehouse.QueryError("Unknown expression identifier `supplier`")
        return {"columns": [], "rows": [], "rows_read": 0, "elapsed_ms": 1.0}
    monkeypatch.setattr(warehouse, "query", query)
    assert ask.ask("question")["sql"] == "SELECT fixed"
    assert "Unknown expression identifier" in prompts[1]


def test_no_repair_when_clickhouse_is_unreachable(model, monkeypatch):
    prompts, answers = model
    answers.append("SELECT 1")

    def query(sql):
        raise warehouse.Unavailable("ClickHouse could not be reached")
    monkeypatch.setattr(warehouse, "query", query)
    with pytest.raises(ask.AskError, match="could not be reached"):
        ask.ask("question")
    assert len(prompts) == 1


def test_needs_a_gemini_key(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    with pytest.raises(ask.AskError, match="Gemini key"):
        ask.ask("question")


@pytest.fixture
def clickhouse(monkeypatch):
    monkeypatch.setattr(config, "CLICKHOUSE_HOST", "example.clickhouse.cloud")
    monkeypatch.setattr(config, "CLICKHOUSE_READER_USER", "reader")
    monkeypatch.setattr(config, "CLICKHOUSE_READER_PASSWORD", "secret")
    sent = []

    def answer(response):
        def post(url, content, auth, timeout):
            sent.append(content)
            if isinstance(response, Exception):
                raise response
            return response
        monkeypatch.setattr(warehouse.httpx, "post", post)
    return sent, answer


def test_query_reads_rows_and_statistics(clickhouse):
    sent, answer = clickhouse
    answer(httpx.Response(200, json={"meta": [{"name": "n", "type": "UInt64"}], "data": [[42]], "rows": 1,
                                     "statistics": {"elapsed": 0.0084, "rows_read": 1077766, "bytes_read": 1}}))
    assert warehouse.query("SELECT count() AS n FROM ledger FORMAT TSV;") == {"columns": ["n"], "rows": [[42]], "rows_read": 1077766, "elapsed_ms": 8.4}
    assert sent[0].endswith("FROM ledger\nFORMAT JSONCompact")


def test_query_errors_are_short_and_unreachable_is_distinct(clickhouse):
    sent, answer = clickhouse
    answer(httpx.Response(500, text="Code: 47. DB::Exception: Unknown identifier x (version 26.6.1)"))
    with pytest.raises(warehouse.QueryError, match="^Code: 47. DB::Exception: Unknown identifier x$"):
        warehouse.query("SELECT x")
    answer(httpx.ConnectError("refused"))
    with pytest.raises(warehouse.Unavailable, match="allow list"):
        warehouse.query("SELECT 1")


def test_not_configured_is_unavailable(monkeypatch):
    monkeypatch.setattr(config, "CLICKHOUSE_HOST", "")
    with pytest.raises(warehouse.Unavailable, match="not configured"):
        warehouse.query("SELECT 1")
