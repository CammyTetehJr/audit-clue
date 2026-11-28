from dataclasses import dataclass, field


@dataclass
class Lead:
    scheme: str
    why: str
    entries: list[str]
    score: float
    request: list[str]
    people: list[str] = field(default_factory=list)  # person IDs, when the ledger already names someone
    amount: float = 0.0


def query(con, sql, params=None):
    cur = con.execute(sql, params or [])
    columns = [d[0] for d in cur.description]
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def policy_amount(con, policy, field):
    row = con.execute("SELECT value FROM policies WHERE policy = ? AND field = ?", [policy, field]).fetchone()
    return float(row[0].replace("USD", "").replace(",", "").strip()) if row else None
