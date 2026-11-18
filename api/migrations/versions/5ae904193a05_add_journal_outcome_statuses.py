"""Add the journal decisions and "in review" to the outcome_status enum.

Revision ID: 5ae904193a05
Revises: 5b8e2d4c9a17
Create Date: 2026-11-18 21:45:00.000000

"""

# revision identifiers, used by Alembic.
revision = '5ae904193a05'
down_revision = '5b8e2d4c9a17'

from alembic import op


NEW_VALUES = ('ACCEPT_W_REVISION', 'REJECT_W_ENCOURAGEMENT', 'REVIEW')


def upgrade():
    # ALTER TYPE ... ADD VALUE cannot run inside a transaction block on older
    # Postgres versions, so end the transaction Alembic opened.
    op.execute("COMMIT")
    for value in NEW_VALUES:
        op.execute("ALTER TYPE outcome_status ADD VALUE IF NOT EXISTS '{}'".format(value))


def downgrade():
    # Postgres cannot drop a value from an enum, and outcome rows may already
    # use the new values, so they are left in place.
    pass
