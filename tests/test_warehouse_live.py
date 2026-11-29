"""Live checks against the ClickHouse service: the reader can only read, and every suggested question answers.

Run with AUDIT_CLUE_LIVE_TESTS=1 (needs the reader settings in .env and this network on the allow list).
"""

import os

import pytest

from auditclue import ask, warehouse

pytestmark = pytest.mark.skipif(os.getenv("AUDIT_CLUE_LIVE_TESTS") != "1" or not warehouse.configured(),
                                reason="live ClickHouse tests are opt-in: AUDIT_CLUE_LIVE_TESTS=1")


@pytest.mark.parametrize("sql", [
    "INSERT INTO ledger (dataset) VALUES ('x')",
    "DROP TABLE ledger",
    "ALTER TABLE ledger DROP PARTITION 'final'",
    "SELECT count() FROM system.users",
    "SELECT 1 SETTINGS max_execution_time = 1000",
])
def test_the_reader_cannot_change_anything(sql):
    with pytest.raises(warehouse.QueryError):
        warehouse.query(sql)


@pytest.mark.parametrize("question, sql", ask.EXAMPLES)
def test_every_suggested_question_answers_on_the_final_ledger(question, sql):
    result = warehouse.query(sql.format(dataset="final"))
    assert result["rows"], question
    assert result["rows_read"] > 0 and result["elapsed_ms"] < 10_000
