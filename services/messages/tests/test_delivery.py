"""The `send` job: retry with a growing wait, nothing given up except an expired link."""

import logging
from datetime import timedelta

from app import delivery
from app.email import FileEmailSender
from app.jobs import jobs
from app.sms import FileSmsSender
from songthrush_common import clock
from songthrush_common.scheduler import run_job

from .conftest import uid
from .test_events import booked, cancelled, refs

TOKEN = "s3cret-Token-value"


def link(world, expires_in=timedelta(minutes=30)):
    return world.event(
        "identity.signin_link_requested",
        {
            "email": "link@home.test",
            "name": "R",
            "language": "cs",
            "url": f"http://localhost:8080/signin/link#token={TOKEN}",
            "expires_at": (clock.now() + expires_in).isoformat(),
        },
    )


class Broken:
    """A sender that refuses some addresses, and remembers who it was asked about."""

    def __init__(self, working, refuse) -> None:
        self.working, self.refuse, self.tried = working, refuse, []

    def send(self, message) -> None:
        address = getattr(message, "to_address", None) or message.to_number
        self.tried.append(address)
        if self.refuse(address):
            # An error that quotes the message, as a real transport's might.
            raise RuntimeError(f"cannot deliver to {address}: {message.body}")
        self.working.send(message)


def broken(world, refuse):
    directory = world.settings.outbox_dir
    email = Broken(FileEmailSender(directory, "S <s@x.test>"), refuse)
    sms = Broken(FileSmsSender(directory), refuse)
    [job] = jobs(email, sms)
    return email, sms, lambda: run_job(world.db, job)


def row(world, address):
    [found] = [m for m in world.messages() if m.to_address == address]
    return found


def test_a_failing_send_is_retried_after_1_2_4_up_to_60_seconds(world, caplog):
    world.family(1)
    world.family(2)
    for family in (uid(1), uid(2)):
        world.event("school.makeup_booked", booked(family))
    email, _, run = broken(world, lambda address: address == "rodic1@home.test")
    with caplog.at_level(logging.WARNING):
        run()
    assert len(world.files()) == 1  # the other one went
    assert row(world, "rodic2@home.test").status == "sent"
    waits = []
    for attempt in range(1, 11):
        failed = row(world, "rodic1@home.test")
        assert (failed.status, failed.attempts) == ("queued", attempt)
        wait = (failed.next_attempt_at - clock.now()).total_seconds()
        waits.append(wait)
        tries = len(email.tried)
        clock.advance(timedelta(seconds=wait - 0.5))
        run()
        assert len(email.tried) == tries  # not yet
        clock.advance(timedelta(seconds=0.5))
        run()
        assert len(email.tried) == tries + 1
    assert waits == [1, 2, 4, 8, 16, 32, 60, 60, 60, 60]
    # Long after, it is still tried, and goes once the sender works.
    clock.advance(timedelta(days=30))
    email.refuse = lambda address: False
    run()
    done = row(world, "rodic1@home.test")
    assert (done.status, done.sent_at) == ("sent", clock.now())
    assert len(world.files()) == 2


def test_a_failing_text_message_does_not_hold_back_the_email(world):
    family = world.family()
    world.event("school.lesson_cancelled", cancelled(refs((family, "E", "x")), same_day=True))
    _, _, run = broken(world, lambda address: address.startswith("+420"))
    run()
    assert (len(world.files()), world.texts()) == (1, [])
    assert sorted((m.channel, m.status) for m in world.messages()) == [
        ("email", "sent"),
        ("sms", "queued"),
    ]
    clock.advance(timedelta(seconds=1))
    world.send()
    assert len(world.texts()) == 1


def test_a_sent_link_is_erased_from_the_row(world):
    link(world)
    assert TOKEN in world.messages()[0].body
    world.send()
    [message] = world.messages()
    assert (message.status, message.body) == ("sent", "")
    assert TOKEN in world.files()[0].read_text()


def test_a_link_that_cannot_go_expires_and_is_erased(world, caplog):
    link(world, timedelta(minutes=2))
    email, _, run = broken(world, lambda address: True)
    with caplog.at_level(logging.DEBUG):
        run()
        clock.advance(timedelta(minutes=2))
        run()
    [message] = world.messages()
    assert (message.status, message.body, message.sent_at) == ("expired", "", None)
    assert len(email.tried) == 1  # not handed over once expired
    assert world.files() == []
    assert "RuntimeError" in caplog.text
    assert TOKEN not in caplog.text and "link@home.test" not in caplog.text


def test_a_link_already_expired_when_it_arrives_is_not_sent(world):
    link(world, timedelta(seconds=-1))
    world.send()
    assert (world.messages()[0].status, world.files()) == ("expired", [])


def test_each_run_takes_a_batch_the_longest_waiting_first(world, monkeypatch):
    monkeypatch.setattr(delivery, "BATCH", 2)
    for number in (1, 2, 3):
        world.event("school.makeup_booked", booked(world.family(number)))
        clock.advance(timedelta(seconds=1))
    world.send()
    assert [m.status for m in world.messages()] == ["sent", "sent", "queued"]
    world.send()
    assert len(world.files()) == 3


def test_a_file_written_before_a_lost_transaction_is_not_doubled(world):
    world.event("school.makeup_booked", booked(world.family()))
    world.send()
    with world.db.session() as session:
        message = session.get(type(world.messages()[0]), world.messages()[0].id)
        message.status, message.sent_at = "queued", None
    world.send()
    assert len(world.files()) == 1
