"""Spec 016 against the whole system. Needs Docker.

The tests share one system and run in the order written: the run-through is first, so it
has the clean start, and the backup and restore then work on the data it made.
"""

import time
from datetime import date, timedelta
from email import message_from_bytes, policy

import pytest
from stacklib import running_stack

pytestmark = [pytest.mark.stack, pytest.mark.timeout(600)]

DATABASES = ("identity", "school", "billing", "messages")
PASSWORD = "correct-horse-battery"
PARENT = "mala@example.com"


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    with running_stack(tmp_path_factory) as stack:
        yield stack


def wait_for(what, look, seconds=60):
    deadline = time.monotonic() + seconds
    while True:
        found = look()
        if found:
            return found
        assert time.monotonic() < deadline, f"waited in vain for {what}"
        time.sleep(1)


def director_command(stack, email):
    """The README's command; the password is typed in, so the test hands it over."""
    stack.compose(
        "exec", "-T", "identity", "songthrush-director",
        "--email", email, "--name", "Ředitel", "--password-stdin",
        stdin=PASSWORD + "\n",
    )  # fmt: skip


def staff_client(stack, email):
    client = stack.client()
    client.ok("POST", "/api/identity/login", {"email": email, "password": PASSWORD})
    return client


def sign_in_parent(stack):
    client = stack.client()

    def link():
        client.ok("POST", "/api/identity/parent-link", {"email": PARENT, "language": "en"})
        time.sleep(3)
        for path in (stack.outbox / "email").glob("*.eml"):
            mail = message_from_bytes(path.read_bytes(), policy=policy.default)
            if mail["To"] == PARENT and "#token=" in mail.get_content():
                return mail.get_content().split("#token=")[1].split()[0]

    token = wait_for("the sign-in link", link)
    client.ok("POST", "/api/identity/parent-link/redeem", {"token": token})
    return client


def test_a5_a_run_through_from_application_to_paid_invoice_on_a_clean_start(stack):
    director_command(stack, "reditel@example.com")
    director = staff_client(stack, "reditel@example.com")
    for role, email in (("office", "kancelar@example.com"), ("teacher", "ucitel@example.com")):
        account = {"email": email, "name": email, "role": role, "password": PASSWORD}
        director.ok("POST", "/api/identity/staff", account)
    office = staff_client(stack, "kancelar@example.com")

    # The office sets the school up. The term has already begun, whenever this runs.
    hours = [{"weekday": d, "opens": "08:00", "closes": "20:00"} for d in range(7)]
    building = office.ok("POST", "/api/school/buildings", {"name": "Zkušebna", "hours": hours})
    room = office.ok(
        "POST", f"/api/school/buildings/{building['id']}/rooms", {"name": "Jedna", "size": 4}
    )
    harp = office.ok("POST", "/api/school/instruments", {"name": "Harfa"})
    today = date.today()
    year = today.year
    office.ok(
        "POST",
        "/api/school/years",
        {
            "term1_start": today.isoformat(),
            "term1_end": (today + timedelta(days=90)).isoformat(),
            "term2_start": (today + timedelta(days=91)).isoformat(),
            "term2_end": date(year + 1, 6, 30).isoformat(),
        },
    )
    director.ok("PUT", f"/api/billing/prices/{year}", {"prices": {"individual-45": 7800}})
    [teacher] = wait_for("the teacher", lambda: office.ok("GET", "/api/school/teachers"))
    spans = [
        {"building_id": building["id"], "weekday": d, "start": "08:00", "end": "20:00"}
        for d in range(7)
    ]
    office.ok("PUT", f"/api/school/teachers/{teacher['id']}/hours", {"hours": spans})

    # A parent applies, the office offers a place, the parent accepts it.
    weekday = (today + timedelta(days=2)).weekday()
    stack.client().ok(
        "POST",
        "/api/school/apply",
        {
            "parent_name": "Petra Malá",
            "email": PARENT,
            "phone": "+420 111",
            "language": "en",
            "child_name": "Eva Malá",
            "birth_date": "2017-05-05",
            "instrument_id": harp["id"],
            "days": [weekday],
            "notice_seen": True,
        },
    )
    [application] = office.ok("GET", "/api/school/applications")
    office.ok(
        "POST",
        f"/api/school/applications/{application['id']}/offer",
        {
            "year": year,
            "term": 1,
            "weekday": weekday,
            "start": "10:00",
            "teacher_id": teacher["id"],
            "room_id": room["id"],
            "length_minutes": 45,
        },
    )
    parent = sign_in_parent(stack)
    [offer] = parent.ok("GET", "/api/school/my/offers")
    parent.ok("POST", f"/api/school/my/offers/{offer['id']}/accept")

    # The invoice goes out and the bank statement pays it.
    office.ok("POST", "/api/school/term-invoices", {"year": year, "term": 1})
    [invoice] = wait_for("the invoice", lambda: office.ok("GET", "/api/billing/invoices"))
    assert (invoice["state"], invoice["total"]) == ("sent", 7800)
    statement = (
        "date;amount;currency;variable_symbol;account_name;message\n"
        f"{today.isoformat()};7800.00;CZK;{invoice['variable_symbol']};Mala Petra;Songthrush\n"
    )
    loaded = office.ok("POST", "/api/billing/bank-statements", {"content": statement})
    assert loaded["paid"] == 1
    [paid] = parent.ok("GET", "/api/billing/my/invoices")
    assert (paid["state"], paid["owed"], paid["paid_on"]) == ("paid", 0, today.isoformat())

    # The README's sample data command, on the same system. Safe to run twice.
    for _ in range(2):
        result = stack.run(["scripts/load-sample-data.sh"])
        assert result.returncode == 0, result.stderr[-4000:]


def in_backup(stack, script):
    return stack.compose("exec", "-T", "backup", "sh", "-c", script).split()


def test_a1_a_run_copies_every_database_and_copies_are_kept_30_days(stack):
    def folders():
        return set(in_backup(stack, "ls /backups"))

    # The nightly schedule made the first copy by itself, named after the day.
    [today] = in_backup(stack, "date +%F")
    assert today in folders()
    assert in_backup(stack, "date +%Z")[0] in ("CET", "CEST")  # the school's night

    def days_ago(days):
        return in_backup(stack, f'date -d "@$(($(date +%s) - {days} * 86400))" +%F')[0]

    old = [days_ago(31), f"before-restore-{days_ago(45)}-101500", f"{days_ago(40)}-120000"]
    kept = [days_ago(30), days_ago(29)]
    in_backup(stack, "cd /backups && mkdir " + " ".join(old + kept))

    before = folders()
    stack.compose("exec", "-T", "backup", "backup.sh")
    [new] = folders() - before
    assert new.startswith(today)  # and this morning's copy is not written over
    for name in (today, new):
        sizes = in_backup(stack, f"cd /backups/{name} && wc -c *.dump | head -4")
        assert sizes[1::2] == sorted(f"{database}.dump" for database in DATABASES)
        assert all(int(size) > 0 for size in sizes[0::2])
    assert not folders() & set(old)
    assert set(kept) <= folders()


def sql(stack, database, command):
    return stack.compose(
        "exec", "-T", f"{database}-db", "psql", "-U", database, "-d", database,
        "-v", "ON_ERROR_STOP=1", "-tAc", command,
    ).strip()  # fmt: skip


def test_a2_one_command_restores_a_chosen_nights_backup(stack):
    def marks():
        return [sql(stack, name, "select value from marker") for name in DATABASES]

    def restore(*args, stdin=""):
        return stack.run(["scripts/restore.sh", *args], stdin=stdin)

    office = staff_client(stack, "kancelar@example.com")
    families = len(office.ok("GET", "/api/school/families"))
    for name in DATABASES:
        sql(stack, name, "create table marker (value text); insert into marker values ('then')")
    stack.compose("exec", "-T", "backup", "backup.sh", "2030-01-15")

    for name in DATABASES:
        sql(stack, name, "update marker set value = 'now'")
    office.ok(
        "POST",
        "/api/school/families",
        {
            "email": "pozdni@example.com",
            "name": "Pozdní",
            "phone": "+420 222",
            "language": "cs",
            "students": [{"name": "Pozdní dítě", "birth_date": "2016-01-01"}],
        },
    )

    listed = restore()
    assert listed.returncode == 1 and "2030-01-15" in listed.stdout
    unknown = restore("2000-01-01", stdin="yes\n")
    assert unknown.returncode != 0 and "no complete backup" in unknown.stderr
    refused = restore("2030-01-15", stdin="no\n")
    assert refused.returncode == 1 and "Nothing changed" in refused.stdout
    # One damaged copy stops the whole restore.
    in_backup(stack, "cp -r /backups/2030-01-15 /backups/2030-01-16")
    in_backup(stack, "echo broken > /backups/2030-01-16/messages.dump")
    assert restore("2030-01-16", stdin="yes\n").returncode != 0
    assert marks() == ["now"] * 4

    done = restore("2030-01-15", stdin="yes\n")
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-4000:]
    assert marks() == ["then"] * 4
    office = staff_client(stack, "kancelar@example.com")
    assert len(office.ok("GET", "/api/school/families")) == families
    [invoice] = office.ok("GET", "/api/billing/invoices")[:1]
    assert invoice["number"]
    # What was there before the restore is kept as a backup of its own.
    assert any(name.startswith("before-restore-") for name in in_backup(stack, "ls /backups"))
    # Events still travel: a family added now reaches identity, which sends a link.
    office.ok(
        "POST",
        "/api/school/families",
        {
            "email": "po-obnove@example.com",
            "name": "Po obnově",
            "phone": "+420 333",
            "language": "cs",
            "students": [{"name": "Dítě", "birth_date": "2016-01-01"}],
        },
    )
    wait_for(
        "the new parent account",
        lambda: sql(
            stack, "identity", "select 1 from accounts where email = 'po-obnove@example.com'"
        ),
    )


def test_a3_the_kubernetes_files_pass_a_schema_check_without_a_cluster(stack):
    result = stack.run(["scripts/check-kubernetes.sh"])
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-4000:]
    assert "Invalid: 0, Errors: 0, Skipped: 0" in result.stdout
