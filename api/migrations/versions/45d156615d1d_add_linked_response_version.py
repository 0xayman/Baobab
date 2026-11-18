"""Add form_response.linked_response_version, the version a review covers.

Revision ID: 45d156615d1d
Revises: 36c15cc6d333
Create Date: 2026-11-19 10:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = '45d156615d1d'
down_revision = '36c15cc6d333'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.add_column('form_response',
                  sa.Column('linked_response_version', sa.Integer(), nullable=True))

    # Every existing review covers the current version of its application.
    op.execute(
        "UPDATE form_response AS review "
        "SET linked_response_version = application.version "
        "FROM form_response AS application, form "
        "WHERE review.linked_response_id = application.id "
        "AND form.id = review.form_id "
        "AND form.form_type = 'review'"
    )


def downgrade():
    op.drop_column('form_response', 'linked_response_version')
