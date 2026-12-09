import time

from st_common.app import create_app, database_from_env

from . import api, handlers, invoicing, models, summer


def create(db):
    def refunds():
        if summer.send_refunds(db):
            time.sleep(60)  # the card provider is in trouble: do not hammer it

    return create_app("billing", db, [api.family, api.office], handlers.HANDLERS, (invoicing.chase,), (refunds,))


def app():
    return create(database_from_env(models.Base))
