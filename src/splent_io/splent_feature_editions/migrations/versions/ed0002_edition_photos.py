"""Edition galleries: the edition_photo join table (edition <-> media_item).

Owns ``edition_photo`` only; it references media_item.id with a plain FK, so
``editions`` now depends on ``media``. No other feature's table is touched.

Revision ID: ed0002_edition_photos
Revises: ed0001_editions
"""

import sqlalchemy as sa
from alembic import op

revision = "ed0002_edition_photos"
down_revision = "ed0001_editions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "edition_photo",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("edition_id", sa.Integer(), nullable=False),
        sa.Column("media_id", sa.Integer(), nullable=False),
        sa.Column("caption", sa.String(length=255), nullable=True),
        sa.Column("order", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["edition_id"], ["edition.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["media_id"], ["media_item.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("edition_id", "media_id", name="uq_edition_photo"),
    )
    op.create_index("ix_edition_photo_edition_id", "edition_photo", ["edition_id"])
    op.create_index("ix_edition_photo_media_id", "edition_photo", ["media_id"])
    op.create_index("ix_edition_photo_order", "edition_photo", ["order"])


def downgrade():
    op.drop_index("ix_edition_photo_order", table_name="edition_photo")
    op.drop_index("ix_edition_photo_media_id", table_name="edition_photo")
    op.drop_index("ix_edition_photo_edition_id", table_name="edition_photo")
    op.drop_table("edition_photo")
