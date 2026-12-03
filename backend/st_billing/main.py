from st_common.app import create_app, database_from_env

from . import api, handlers, invoicing, models


def create(db):
    return create_app("billing", db, [api.family, api.office], handlers.HANDLERS, (invoicing.chase,))


def app():
    return create(database_from_env(models.Base))
