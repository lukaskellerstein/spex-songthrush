from st_common.app import create_app, database_from_env

from . import api, handlers, models


def create(db):
    return create_app("identity", db, [api.router, api.internal], handlers.HANDLERS)


def app():
    return create(database_from_env(models.Base))
