import pytest

from app.domain import preferences

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "topic", ["offer", "cancellation_email", "cancellation_sms", "makeup_booked", "announcement"]
)
def test_choosable_topics_are_on_unless_turned_off(topic):
    assert preferences.wanted(topic, {})
    assert not preferences.wanted(topic, {topic: False})
    assert preferences.wanted(topic, {topic: True})


@pytest.mark.parametrize("topic", ["invoice", "reminder", "sign_in"])
def test_invoices_reminders_and_sign_in_cannot_be_turned_off(topic):
    assert topic not in preferences.CHOOSABLE
    assert preferences.wanted(topic, {topic: False})
