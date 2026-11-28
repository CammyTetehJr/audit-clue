"""Ledger tells for the schemes learned on Practice. A lead says what to request, not who to accuse."""

from .base import Lead
from .journals import self_approved_outside_delegation, wires_to_unlisted_payee
from .payables import rekeyed_invoice_paid_twice
from .people import claims_under_second_approval, new_hire_overpaid

DETECTORS = [self_approved_outside_delegation, wires_to_unlisted_payee, rekeyed_invoice_paid_twice, new_hire_overpaid, claims_under_second_approval]


def run_all(con) -> list[Lead]:
    return sorted((lead for detector in DETECTORS for lead in detector(con)), key=lambda l: -l.score)
