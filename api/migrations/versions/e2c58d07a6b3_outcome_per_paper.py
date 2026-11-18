"""Link an outcome to the paper and version it decides.

Adds outcome.form_response_id and outcome.form_response_version. An existing
outcome is linked to its person's submitted response to the event's
application form when they have exactly one; otherwise it stays a decision on
the person.

Revision ID: e2c58d07a6b3
Revises: b7e3a1c94f20
Create Date: 2026-11-19 03:00:00.000000

"""

# revision identifiers, used by Alembic.
revision = 'e2c58d07a6b3'
down_revision = 'b7e3a1c94f20'

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.add_column('outcome', sa.Column('form_response_id', sa.Integer(), nullable=True))
    op.add_column('outcome', sa.Column('form_response_version', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_outcome_form_response_id', 'outcome', 'form_response',
                          ['form_response_id'], ['id'], ondelete='SET NULL')
    op.create_index('idx_outcome_form_response_id', 'outcome', ['form_response_id'])

    op.execute(
        "UPDATE outcome "
        "SET form_response_id = paper.id, form_response_version = paper.version "
        "FROM form_response AS paper, form "
        "WHERE form.id = paper.form_id "
        "AND form.event_id = outcome.event_id "
        "AND form.form_type = 'application' "
        "AND paper.user_id = outcome.user_id "
        "AND paper.is_submitted "
        "AND (SELECT count(*) FROM form_response AS other "
        "     JOIN form AS other_form ON other_form.id = other.form_id "
        "     WHERE other_form.event_id = outcome.event_id "
        "     AND other_form.form_type = 'application' "
        "     AND other.user_id = outcome.user_id "
        "     AND other.is_submitted) = 1"
    )


def downgrade():
    op.drop_index('idx_outcome_form_response_id', table_name='outcome')
    op.drop_constraint('fk_outcome_form_response_id', 'outcome', type_='foreignkey')
    op.drop_column('outcome', 'form_response_version')
    op.drop_column('outcome', 'form_response_id')
