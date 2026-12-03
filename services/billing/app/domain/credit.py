"""A family's credit and an invoice: the total is never below zero."""


def settle(charged: int, balance: int) -> tuple[int, int]:
    """Returns (the credit line, the total). The line is also what the ledger changes by."""
    if charged < 0:
        return -charged, 0
    used = min(max(balance, 0), charged)
    return -used, charged - used
