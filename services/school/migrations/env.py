from app.db.models import Base
from common import migrate

migrate.run("school", Base.metadata, extensions=("btree_gist",))
