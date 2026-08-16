"""Edition photos gain a kind: gallery photo vs poster (cartel).

Revision ID: ed0003_photo_kind
Revises: ed0002_edition_photos
"""

import sqlalchemy as sa
from alembic import op

revision = "ed0003_photo_kind"
down_revision = "ed0002_edition_photos"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "edition_photo",
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="photo"),
    )
    op.create_index("ix_edition_photo_kind", "edition_photo", ["kind"])


def downgrade():
    op.drop_index("ix_edition_photo_kind", table_name="edition_photo")
    op.drop_column("edition_photo", "kind")
