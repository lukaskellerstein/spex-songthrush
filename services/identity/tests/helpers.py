import uuid

from app.db.models import shared
from app.events import families
from common import testing


def make_parent(db, email="rodic@example.test"):
    family = str(uuid.uuid4())
    testing.deliver(
        db,
        shared,
        families.family_changed,
        "family_changed",
        {"family_id": family, "language": "cs", "contacts": [{"email": email, "name": "Rodič"}]},
    )
    return family
