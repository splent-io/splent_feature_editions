from __future__ import annotations

from datetime import date, datetime

from splent_framework.db import db
from splent_framework.repositories.BaseRepository import BaseRepository

from splent_io.splent_feature_editions.models import (
    Edition,
    EditionPhoto,
    EditionSponsor,
)
from splent_io.splent_feature_events.models import Event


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

    # ── Photos and posters ──────────────────────────────────────────────
    def photos(self, edition_id: int, kind: str) -> list[EditionPhoto]:
        return (
            EditionPhoto.query.filter_by(edition_id=edition_id, kind=kind)
            .order_by(EditionPhoto.order.asc(), EditionPhoto.id.asc())
            .all()
        )

    def last_photo_order(self, edition_id: int, kind: str) -> int:
        return (
            db.session.query(db.func.coalesce(db.func.max(EditionPhoto.order), 0))
            .filter(EditionPhoto.edition_id == edition_id, EditionPhoto.kind == kind)
            .scalar()
            or 0
        )

    def delete_photo(self, edition_id: int, media_id: int, kind: str) -> None:
        EditionPhoto.query.filter_by(
            edition_id=edition_id, media_id=media_id, kind=kind
        ).delete()

    # ── Sponsors ────────────────────────────────────────────────────────
    def sponsors(self, edition_id: int) -> list[EditionSponsor]:
        return (
            EditionSponsor.query.filter_by(edition_id=edition_id)
            .order_by(EditionSponsor.order.asc(), EditionSponsor.id.asc())
            .all()
        )

    def last_sponsor_order(self, edition_id: int) -> int:
        return (
            db.session.query(db.func.coalesce(db.func.max(EditionSponsor.order), 0))
            .filter(EditionSponsor.edition_id == edition_id)
            .scalar()
            or 0
        )

    def delete_sponsor(self, edition_id: int, partner_id: int) -> None:
        EditionSponsor.query.filter_by(
            edition_id=edition_id, partner_id=partner_id
        ).delete()


class EditionEventsRepository(BaseRepository):
    """The events, by the edition they belong to."""

    def __init__(self):
        super().__init__(Event)

    def _of(self, edition_id: int, published_only: bool = True):
        query = Event.query.filter(Event.edition_id == edition_id)
        if published_only:
            query = query.filter(Event.published.is_(True))
        return query

    def programme(self, edition_id: int, published_only: bool = True) -> list[Event]:
        return (
            self._of(edition_id, published_only)
            .order_by(Event.starts_at.asc(), Event.order.asc(), Event.title.asc())
            .all()
        )

    def published_by_start(self, edition_id: int) -> list[Event]:
        return (
            self._of(edition_id)
            .order_by(Event.starts_at.asc(), Event.order.asc())
            .all()
        )

    def first_timed(self, edition_id: int) -> Event | None:
        return (
            self._of(edition_id)
            .filter(Event.starts_at.isnot(None))
            .order_by(Event.starts_at.asc())
            .first()
        )

    def count_published(self, edition_id: int) -> int:
        return self._of(edition_id).count()

    def adopt_between(self, edition_id: int, start: datetime, end: datetime) -> int:
        """Attach the events of that time that have no edition. How many."""
        return (
            Event.query.filter(Event.edition_id.is_(None))
            .filter(Event.starts_at.isnot(None))
            .filter(Event.starts_at >= start, Event.starts_at <= end)
            .update({"edition_id": edition_id}, synchronize_session=False)
        )

    def release(self, edition_id: int) -> None:
        """Leave the events of an edition without one."""
        Event.query.filter(Event.edition_id == edition_id).update(
            {"edition_id": None}, synchronize_session=False
        )
