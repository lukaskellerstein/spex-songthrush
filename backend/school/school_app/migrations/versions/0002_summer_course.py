"""summer course; tell the other services every child's date of birth"""
import uuid

from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('summer_courses',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('room_id', sa.String(length=36), nullable=False),
    sa.Column('cancelled', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], name=op.f('fk_summer_courses_room_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_summer_courses'))
    )
    op.create_index(op.f('ix_summer_courses_room_id'), 'summer_courses', ['room_id'], unique=False)

    # Billing checks the age at booking and has not been told the dates of birth until now.
    children = sa.table('children', sa.column('id', sa.String), sa.column('family_id', sa.String),
                        sa.column('first_name', sa.String), sa.column('last_name', sa.String),
                        sa.column('birth_date', sa.Date))
    outbox = sa.table('outbox', sa.column('event_id', sa.String), sa.column('type', sa.String),
                      sa.column('data', sa.JSON))
    for c in op.get_bind().execute(sa.select(children)).all():
        op.get_bind().execute(outbox.insert().values(
            event_id=str(uuid.uuid4()), type='school.child.upserted',
            data={'child_id': c.id, 'family_id': c.family_id, 'name': f'{c.first_name} {c.last_name}',
                  'birth_date': c.birth_date.isoformat()}))


def downgrade() -> None:
    op.drop_index(op.f('ix_summer_courses_room_id'), table_name='summer_courses')
    op.drop_table('summer_courses')
