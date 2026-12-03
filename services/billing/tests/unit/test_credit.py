import pytest

from app.domain.credit import settle

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("charged", "balance", "line", "total"),
    [
        (1000, 0, 0, 1000),
        (1000, 300, -300, 700),
        (1000, 1500, -1000, 0),  # the rest of the credit carries forward
        (-540, 0, 540, 0),  # more to give back than to pay: it becomes credit
        (-540, 100, 540, 0),
        (0, 100, 0, 0),
    ],
)
def test_total_is_never_below_zero(charged, balance, line, total):
    assert settle(charged, balance) == (line, total)
