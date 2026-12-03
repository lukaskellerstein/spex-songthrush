from datetime import date

from sqlalchemy import func, select

from st_billing import models as billing_models, sample as billing_sample
from st_common import clock
from st_common.db import Database
from st_common.sample_ids import TEACHERS, teacher_email, teacher_id
from st_identity import models as identity_models, sample as identity_sample
from st_school import models, sample, setup


def count(s, model, *where):
    return s.scalar(select(func.count()).select_from(model).where(*where))


def test_the_sample_school_of_the_decisions(pg_url):
    school = Database.fresh(pg_url("school"), models.Base)
    identity = Database.fresh(pg_url("identity"), identity_models.Base)
    billing = Database.fresh(pg_url("billing"), billing_models.Base)
    clock.freeze(None)
    with identity.session() as s:
        identity_sample.load(s, "a-sample-password")
    with school.session() as s:
        sample.load(s, today=date(2026, 12, 3))
    with billing.session() as s:
        billing_sample.load(s)
    with school.session() as s:
        assert (count(s, models.Building), count(s, models.Room), count(s, models.Teacher)) == (2, 11, 22)
        assert 38 <= count(s, models.Family) <= 42
        assert count(s, models.Room, models.Room.has_piano) == 5
        assert count(s, models.Room, models.Room.grand_piano) == 1
        terms = [(t.starts, t.ends) for t in s.scalars(select(models.Term).order_by(models.Term.number))]
        assert terms == [(date(2026, 9, 1), date(2027, 1, 31)), (date(2027, 2, 1), date(2027, 6, 30))]
        off = {(d.starts, d.ends) for d in s.scalars(select(models.DayOff).where(models.DayOff.holiday.is_(False)))}
        assert (date(2026, 12, 23), date(2027, 1, 3)) in off and (date(2027, 3, 25), date(2027, 3, 25)) in off
        assert len(off) == 5
        assert count(s, models.Enrolment, models.Enrolment.status == "active") >= 45
        assert count(s, models.Application, models.Application.status == "waiting") >= 2
        assert count(s, models.Lesson, models.Lesson.date >= clock.today()) > 100
        teacher_ids = set(s.scalars(select(models.Teacher.id)))
    with identity.session() as s:
        accounts = set(s.scalars(select(identity_models.Account.id).where(identity_models.Account.role == "teacher")))
        assert accounts == teacher_ids
        assert count(s, identity_models.Account, identity_models.Account.role == "director") == 0
    with billing.session() as s:
        prices = {p.code: p.amount for p in s.scalars(select(billing_models.Price))}
        assert (prices["individual_30"], prices["individual_45"], prices["individual_60"]) == (5400, 7800, 10200)
        assert (prices["theory"], prices["songbirds"], prices["ensemble"]) == (2900, 3200, 2400)
        assert (prices["rent"], prices["deposit"]) == (900, 2000)
        assert 38 <= count(s, billing_models.Instrument) <= 42
        assert count(s, billing_models.Rate) == 22


def test_loading_survives_teachers_already_told_by_events_and_a_rerun(pg_url):
    school = Database.fresh(pg_url("school"), models.Base)
    identity = Database.fresh(pg_url("identity"), identity_models.Base)
    billing = Database.fresh(pg_url("billing"), billing_models.Base)
    for _ in range(2):  # a failed first run must be repeatable
        with identity.session() as s:
            identity_sample.load(s, "a-sample-password")
        with billing.session() as s:
            billing_sample.load(s)
    with school.session() as s:
        for i, (name, _) in enumerate(TEACHERS):
            s.add(models.Teacher(id=teacher_id(i), name=name, email=teacher_email(i)))
    with school.session() as s:
        sample.load(s, today=date(2026, 12, 3))
    with school.session() as s:
        assert count(s, models.Teacher) == 22


def test_an_empty_school_already_offers_the_seven_instruments_once(pg_url):
    school = Database.fresh(pg_url("school"), models.Base)
    for _ in range(2):  # every start
        with school.session() as s:
            setup.ensure_instruments(s)
    with school.session() as s:
        sample.load(s, today=date(2026, 12, 3))
        assert count(s, models.Course, models.Course.kind == "individual") == 7
