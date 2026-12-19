"""Store outcome.status as text instead of the outcome_status Postgres enum.

The column keeps the status names (ACCEPTED, REJECTED, ...), now as text that
the application checks against its Status enum, so adding a decision no longer
needs an ALTER TYPE migration. The enum type is dropped.

Revision ID: f3a9d27c5b81
Revises: e8a31f0c7b52
Create Date: 2026-12-19 15:31:07.000000

"""

# revision identifiers, used by Alembic.
revision = 'f3a9d27c5b81'
down_revision = 'e8a31f0c7b52'

from alembic import op

# The values the enum held before this migration (a4662031beca and
# 5ae904193a05), for the downgrade. REVIEW was never one of them.
STATUSES = ('ACCEPTED', 'REJECTED', 'WAITLIST', 'ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT')


def upgrade():
    op.execute("ALTER TABLE outcome ALTER COLUMN status TYPE VARCHAR(50) USING status::text")
    op.execute("DROP TYPE IF EXISTS outcome_status")


def downgrade():
    op.execute("CREATE TYPE outcome_status AS ENUM ({})".format(
        ', '.join("'{}'".format(status) for status in STATUSES)))
    op.execute("ALTER TABLE outcome ALTER COLUMN status TYPE outcome_status "
               "USING status::outcome_status")
