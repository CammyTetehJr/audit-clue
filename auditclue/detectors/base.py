from dataclasses import dataclass, field


@dataclass
class Lead:
    detector: str
    why: str
    entries: list[str]
    amount: float = 0.0
    people: list[str] = field(default_factory=list)
    score: float = 1.0


def query(con, sql):
    cur = con.execute(sql)
    columns = [d[0] for d in cur.description]
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def present(values):
    return [v for v in values if v]
