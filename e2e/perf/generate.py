"""A school of full size (SC-008): 280 students, 22 teachers, 11 rooms, a term of lessons.

Run inside the school service of a throw-away system, never on real data:
    docker compose exec -T school python - < e2e/perf/generate.py
"""

from sqlalchemy import select

from app.cli import sample_data
from app.db.models import Building
from common.config import load_settings
from common.db import Database

with Database(load_settings("school").database_url).transaction() as session:
    if session.scalar(select(Building.id).limit(1)):
        raise SystemExit("The system already holds school data. Nothing was changed.")
    # Every third family has two children: 210 families make 280 students.
    print(sample_data.load(session, families=210))
