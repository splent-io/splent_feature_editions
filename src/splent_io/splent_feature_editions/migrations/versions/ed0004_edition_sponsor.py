"""Edition sponsors: the edition_sponsor join table (edition <-> partner).

Owns ``edition_sponsor`` only; references partner.id with a plain FK, so
``editions`` now also depends on ``partners``.

Revision ID: ed0004_edition_sponsor
Revises: ed0003_photo_kind
"""

import sqlalchemy as sa
from alembic import op

revision = "ed0004_edition_sponsor"
down_revision = "ed0003_photo_kind"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "edition_sponsor",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("edition_id", sa.Integer(), nullable=False),
        sa.Column("partner_id", sa.Integer(), nullable=False),
        sa.Column("order", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["edition_id"], ["edition.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["partner_id"], ["partner.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("edition_id", "partner_id", name="uq_edition_sponsor"),
    )
    op.create_index("ix_edition_sponsor_edition_id", "edition_sponsor", ["edition_id"])
    op.create_index("ix_edition_sponsor_partner_id", "edition_sponsor", ["partner_id"])
    op.create_index("ix_edition_sponsor_order", "edition_sponsor", ["order"])


def downgrade():
    op.drop_index("ix_edition_sponsor_order", table_name="edition_sponsor")
    op.drop_index("ix_edition_sponsor_partner_id", table_name="edition_sponsor")
    op.drop_index("ix_edition_sponsor_edition_id", table_name="edition_sponsor")
    op.drop_table("edition_sponsor")
