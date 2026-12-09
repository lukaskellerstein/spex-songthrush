"""summer course bookings"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('children', sa.Column('birth_date', sa.Date(), nullable=True))
    op.create_table('summer_courses',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.Column('start_time', sa.String(length=5), nullable=False),
    sa.Column('end_time', sa.String(length=5), nullable=False),
    sa.Column('room', sa.String(length=100), nullable=False),
    sa.Column('building', sa.String(length=100), nullable=False),
    sa.Column('price', sa.Integer(), nullable=True),
    sa.Column('confirmed_on', sa.Date(), nullable=True),
    sa.Column('cancelled_on', sa.Date(), nullable=True),
    sa.Column('cancel_reason', sa.String(length=10), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_summer_courses'))
    )
    op.create_table('summer_bookings',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('course_id', sa.String(length=36), nullable=False),
    sa.Column('family_id', sa.String(length=36), nullable=False),
    sa.Column('child_id', sa.String(length=36), nullable=False),
    sa.Column('child_name', sa.String(length=200), nullable=False),
    sa.Column('amount', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('held_until', sa.DateTime(timezone=True), nullable=False),
    sa.Column('paid_on', sa.Date(), nullable=True),
    sa.Column('refunded_on', sa.Date(), nullable=True),
    sa.ForeignKeyConstraint(['course_id'], ['summer_courses.id'], name=op.f('fk_summer_bookings_course_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_summer_bookings'))
    )
    op.create_index(op.f('ix_summer_bookings_course_id'), 'summer_bookings', ['course_id'], unique=False)
    op.create_index(op.f('ix_summer_bookings_family_id'), 'summer_bookings', ['family_id'], unique=False)


def downgrade() -> None:
    op.drop_table('summer_bookings')
    op.drop_table('summer_courses')
    op.drop_column('children', 'birth_date')
