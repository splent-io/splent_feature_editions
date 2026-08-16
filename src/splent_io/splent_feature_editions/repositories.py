from __future__ import annotations

from datetime import date

from splent_io.splent_feature_editions.models import Edition
from splent_framework.repositories.BaseRepository import BaseRepository


class EditionsRepository(BaseRepository):
    def __init__(self):
        super().__init__(Edition)

    def list_all(self) -> list[Edition]:
        """Every edition, newest first (admin)."""
        return Edition.query.order_by(
            Edition.starts_on.desc(), Edition.number.desc(), Edition.id.desc()
        ).all()

    def list_published(self) -> list[Edition]:
        """Published editions, newest first (public archive)."""
        return (
            Edition.query.filter_by(published=True)
            .order_by(
                Edition.starts_on.desc(), Edition.number.desc(), Edition.id.desc()
            )
            .all()
        )

    def get_by_slug(self, slug: str) -> Edition | None:
        return Edition.query.filter_by(slug=slug).first()

    def flagged_current(self) -> Edition | None:
        return (
            Edition.query.filter_by(is_current=True, published=True)
            .order_by(Edition.id.desc())
            .first()
        )

    def latest_published(self) -> Edition | None:
        return (
            Edition.query.filter_by(published=True)
            .order_by(
                Edition.starts_on.desc(), Edition.number.desc(), Edition.id.desc()
            )
            .first()
        )

    def clear_current(self, except_id: int | None = None) -> None:
        query = Edition.query.filter_by(is_current=True)
        if except_id is not None:
            query = query.filter(Edition.id != except_id)
        query.update({"is_current": False}, synchronize_session=False)

    def covering(self, day: date) -> Edition | None:
        """The edition whose date range contains ``day``, if any."""
        return (
            Edition.query.filter(Edition.starts_on <= day, Edition.ends_on >= day)
            .order_by(Edition.id.desc())
            .first()
        )
