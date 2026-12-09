from st_common.app import create_app, database_from_env

from . import api_family, api_office, api_teacher, handlers, joining, lessons, models, people, setup, summer

JOBS = (joining.lapse_unconfirmed, lessons.run_refunds, people.erase_departed, summer.decide)


def create(db):
    routers = [api_family.router, api_teacher.router, api_office.router]
    return create_app("school", db, routers, handlers.HANDLERS, JOBS)


def app():
    db = database_from_env(models.Base)
    with db.session() as s:
        setup.ensure_instruments(s)
    return create(db)
