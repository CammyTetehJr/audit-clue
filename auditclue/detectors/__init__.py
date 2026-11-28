"""Lead detectors over free data. A lead is a reason to look, not a verdict."""

from .approvals import over_authority, self_approval, split_purchases
from .base import Lead
from .staff import duplicate_expense, ghost_payroll
from .suppliers import disclosed_interest, duplicate_payment, fast_payment, unknown_supplier

DETECTORS = [
    over_authority, self_approval, split_purchases,
    duplicate_payment, unknown_supplier, fast_payment, disclosed_interest,
    ghost_payroll, duplicate_expense,
]


def run_all(con) -> list[Lead]:
    return [lead for detector in DETECTORS for lead in detector(con)]
