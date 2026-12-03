from st_common.app import create_app, database_from_env

from . import api, handlers, models, service


def create(db):
    return create_app("messages", db, [api.router], handlers.HANDLERS, tickers=(lambda: service.deliver(db),))


def app():
    return create(database_from_env(models.Base))
