"""Read-only queries against the ClickHouse warehouse, as a user that can only SELECT from audit_clue."""

import re

import httpx

from . import config

FORMAT_CLAUSE = re.compile(r"\bFORMAT\s+\w+\s*$", re.I)


class QueryError(RuntimeError):
    pass


class Unavailable(QueryError):
    # Not the query's fault: no configuration or no connection, so rewriting the SQL will not help.
    pass


def configured():
    return all((config.CLICKHOUSE_HOST, config.CLICKHOUSE_READER_USER, config.CLICKHOUSE_READER_PASSWORD))


def query(sql):
    # Rows plus ClickHouse's own statistics: rows read and server time.
    if not configured():
        raise Unavailable("ClickHouse is not configured: set CLICKHOUSE_HOST and the reader user in .env")
    body = FORMAT_CLAUSE.sub("", sql.strip().rstrip(";")).rstrip() + "\nFORMAT JSONCompact"
    try:
        r = httpx.post(f"https://{config.CLICKHOUSE_HOST}:8443/", content=body, timeout=30,
                       auth=(config.CLICKHOUSE_READER_USER, config.CLICKHOUSE_READER_PASSWORD))
    except httpx.HTTPError as e:
        raise Unavailable(f"ClickHouse could not be reached ({type(e).__name__}); is this network on the allow list?") from e
    if r.status_code != 200:
        raise QueryError(r.text.strip().split(" (version")[0][:500])
    data = r.json()
    stats = data.get("statistics", {})
    return {"columns": [c["name"] for c in data["meta"]], "rows": data["data"], "rows_read": stats.get("rows_read", 0),
            "elapsed_ms": round(stats.get("elapsed", 0) * 1000, 1)}
