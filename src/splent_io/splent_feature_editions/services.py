from __future__ import annotations

from datetime import date, datetime

from splent_framework.db import db
from splent_framework.services.BaseService import BaseService
from splent_framework.services.service_locator import service_proxy
from splent_framework.utils.text import slugify as _slugify

from splent_io.splent_feature_editions.models import (
    Edition,
    EditionPhoto,
    EditionSponsor,
)
from splent_io.splent_feature_editions.repositories import EditionsRepository
from splent_io.splent_feature_events.models import Event


def _choice_key(choice):
    """An edition of the events form's selector by its id, and "No edition"
    (None) as None, so a listener may answer with editions or with ids."""
    return getattr(choice, "id", choice)


class EditionsService(BaseService):
    def __init__(self):
        super().__init__(EditionsRepository())

    # ── Queries ─────────────────────────────────────────────────────────
    def list_all(self):
        return self.repository.list_all()

    def list_published(self):
        return self.repository.list_published()

    def get_by_slug(self, slug: str):
        return self.repository.get_by_slug(slug)

    def current(self):
        """The edition the site is about right now.

        The one an administrator flagged as current; failing that, the most
        recent published one, so a site that never touched the flag still
        shows its latest edition rather than nothing.
        """
        return self.repository.flagged_current() or self.repository.latest_published()

    # What current() reads of an edition: the flag, whether it is published,
    # and the start date and number that order the published ones. A save
    # that changes none of them leaves the current edition where it is.
    CURRENT_FIELDS = ("is_current", "published", "starts_on", "number")

    def current_if_saved(self, edition: Edition, data: dict):
        """The edition current() would return were *edition*, one already
        stored, saved with *data*, the edit form's values, with nothing
        saved.

        The values current() reads (CURRENT_FIELDS) are written inside a
        savepoint, keeping the flag exclusive as save() does, current() is
        asked, and the savepoint is rolled back, so the answer comes from
        the query current() runs and cannot drift from it. The session's
        pending changes, if any, are flushed first, as begin_nested does,
        and every object it holds is expired afterwards, so nothing read
        inside the savepoint outlives it.
        """
        changes = {
            key: data[key]
            for key in self.CURRENT_FIELDS
            if key in data and getattr(edition, key) != data[key]
        }
        # Nothing current() reads changes, and save() clears no other flag
        # unless the edition is flagged, so the answer is current() as it
        # stands. A flagged edition still goes through the savepoint, since
        # saving it clears every other flag, which moves the current edition
        # when another flagged edition is the one current() returns.
        if not changes and not edition.is_current:
            return self.current()
        savepoint = db.session.begin_nested()
        try:
            for key, value in changes.items():
                setattr(edition, key, value)
            db.session.flush()
            if edition.is_current:
                self.repository.clear_current(except_id=edition.id)
            return self.current()
        finally:
            savepoint.rollback()
            db.session.expire_all()

    def current_moves_if_added(self, data: dict) -> bool:
        """Whether current() would return another edition were a new edition
        saved with *data*, the new edition form's values, with nothing
        saved.

        As in current_if_saved, the new edition is written inside a
        savepoint with the values current() reads (CURRENT_FIELDS) and the
        columns a row needs, keeping the flag exclusive as save() does,
        current() is asked before and inside it, and the savepoint is rolled
        back, so the answer comes from the query current() runs. A new
        edition that is neither flagged nor published never moves it, and
        is answered without the savepoint. A missing "published" counts as
        published, the column's default.
        """
        if not data.get("is_current") and not data.get("published", True):
            return False
        before = self.current()
        before_id = before.id if before is not None else None
        edition = Edition(
            name=data.get("name") or "",
            slug=self.unique_slug(data.get("slug") or data.get("name") or ""),
            **{key: data[key] for key in self.CURRENT_FIELDS if key in data},
        )
        savepoint = db.session.begin_nested()
        try:
            db.session.add(edition)
            db.session.flush()
            if edition.is_current:
                self.repository.clear_current(except_id=edition.id)
            after = self.current()
            return (after.id if after is not None else None) != before_id
        finally:
            savepoint.rollback()
            db.session.expire_all()

    def past(self, current=None):
        """Published editions other than the current one, newest first."""
        current = current or self.current()
        return [e for e in self.repository.list_published() if e is not current]

    # ── Calendar ────────────────────────────────────────────────────────
    @staticmethod
    def today() -> date:
        try:
            from zoneinfo import ZoneInfo

            return datetime.now(ZoneInfo("Europe/Madrid")).date()
        except Exception:
            return date.today()

    def is_over(self, edition, today: date | None = None) -> bool:
        """Finished editions have no countdown and read in the past tense."""
        last = edition.ends_on or edition.starts_on
        return last is not None and last < (today or self.today())

    def countdown_target(self, edition):
        """ISO local datetime the homepage counts down to, or "" when there
        is nothing to wait for. The first timed event of the edition wins
        over the bare opening day, so the counter hits zero as the doors
        open, not at midnight."""
        if edition is None or self.is_over(edition):
            return ""
        first = (
            self._events_query(edition)
            .filter(Event.starts_at.isnot(None))
            .order_by(Event.starts_at.asc())
            .first()
        )
        if first is not None:
            return first.starts_at.strftime("%Y-%m-%dT%H:%M:%S")
        if edition.starts_on:
            return edition.starts_on.strftime("%Y-%m-%dT00:00:00")
        return ""

    # ── Programme ───────────────────────────────────────────────────────
    @staticmethod
    def _events_query(edition, published_only: bool = True):
        query = Event.query.filter(Event.edition_id == edition.id)
        if published_only:
            query = query.filter(Event.published.is_(True))
        return query

    def events(self, edition, published_only: bool = True):
        return (
            self._events_query(edition, published_only)
            .order_by(Event.starts_at.asc(), Event.order.asc(), Event.title.asc())
            .all()
        )

    def event_count(self, edition) -> int:
        return self._events_query(edition).count()

    def programme(self, edition):
        """The edition's published events grouped by day, in order.

        Returns a list of ``{"date": date | None, "events": [...]}``. Timed
        events come first day by day; events with no date close the list
        under ``None`` so a workshop that is announced before it is scheduled
        still shows on the programme.
        """
        days: dict = {}
        undated = []
        for event in self.events(edition):
            if event.starts_at is None:
                undated.append(event)
                continue
            days.setdefault(event.starts_at.date(), []).append(event)
        out = [{"date": d, "events": days[d]} for d in sorted(days)]
        if undated:
            out.append({"date": None, "events": undated})
        return out

    # ── Photos & posters (per-edition media) ────────────────────────────
    def photos(self, edition, kind: str = "photo"):
        """The edition's media of ``kind`` ("photo" or "poster"), in order."""
        return (
            EditionPhoto.query.filter_by(edition_id=edition.id, kind=kind)
            .order_by(EditionPhoto.order.asc(), EditionPhoto.id.asc())
            .all()
        )

    def posters(self, edition):
        return self.photos(edition, kind="poster")

    def photo_media_ids(self, edition, kind: str = "photo") -> set:
        return {
            p.media_id
            for p in EditionPhoto.query.filter_by(
                edition_id=edition.id, kind=kind
            ).all()
        }

    def attach_photos(self, edition, media_ids, kind: str = "photo") -> int:
        """Add media items to the edition's gallery/posters, skipping any
        already there. Returns how many were added (appended at the end)."""
        existing = self.photo_media_ids(edition, kind)
        start = (
            db.session.query(db.func.coalesce(db.func.max(EditionPhoto.order), 0))
            .filter(EditionPhoto.edition_id == edition.id, EditionPhoto.kind == kind)
            .scalar()
            or 0
        )
        added = 0
        for mid in media_ids:
            mid = int(mid)
            if mid in existing:
                continue
            added += 1
            db.session.add(
                EditionPhoto(
                    edition_id=edition.id, media_id=mid, kind=kind, order=start + added
                )
            )
            existing.add(mid)
        if added:
            db.session.commit()
        return added

    def detach_photo(self, edition, media_id, kind: str = "photo") -> None:
        EditionPhoto.query.filter_by(
            edition_id=edition.id, media_id=int(media_id), kind=kind
        ).delete()
        db.session.commit()

    def reorder_photos(self, edition, media_ids_in_order, kind: str = "photo") -> None:
        by_media = {p.media_id: p for p in self.photos(edition, kind)}
        for i, mid in enumerate(media_ids_in_order):
            row = by_media.get(int(mid))
            if row is not None:
                row.order = i
        db.session.commit()

    # ── Sponsors (per-edition partners) ─────────────────────────────────
    def sponsors(self, edition):
        """The edition's sponsors/collaborators, in display order (each has a
        ``.partner`` with name/logo)."""
        return (
            EditionSponsor.query.filter_by(edition_id=edition.id)
            .order_by(EditionSponsor.order.asc(), EditionSponsor.id.asc())
            .all()
        )

    def sponsor_partner_ids(self, edition) -> set:
        return {
            s.partner_id
            for s in EditionSponsor.query.filter_by(edition_id=edition.id).all()
        }

    def attach_sponsors(self, edition, partner_ids) -> int:
        existing = self.sponsor_partner_ids(edition)
        start = (
            db.session.query(db.func.coalesce(db.func.max(EditionSponsor.order), 0))
            .filter(EditionSponsor.edition_id == edition.id)
            .scalar()
            or 0
        )
        added = 0
        for pid in partner_ids:
            pid = int(pid)
            if pid in existing:
                continue
            added += 1
            db.session.add(
                EditionSponsor(
                    edition_id=edition.id, partner_id=pid, order=start + added
                )
            )
            existing.add(pid)
        if added:
            db.session.commit()
        return added

    def detach_sponsor(self, edition, partner_id) -> None:
        EditionSponsor.query.filter_by(
            edition_id=edition.id, partner_id=int(partner_id)
        ).delete()
        db.session.commit()

    # ── Speakers (derived from the programme) ────────────────────────────
    @staticmethod
    def _split_speakers(text):
        """A talk's speaker field may name several people; split it into
        individual names, dropping a trailing affiliation in parentheses."""
        import re

        text = re.sub(r"\s*\([^)]*\)\s*$", "", (text or "").strip())
        parts = re.split(r"\s*(?:,| y | & |;| e )\s*", text)
        return [p.strip() for p in parts if p.strip()]

    def speakers(self, edition):
        """The edition's speakers, derived from its programme: the distinct
        people named in its events, matched to a team profile when the team
        feature is installed and a published member carries that name. Each
        entry is ``{"name", "member"}`` (member may be None); a person is
        listed once even if they gave several talks."""
        from splent_io.splent_feature_events.models import Event

        try:
            team = service_proxy("TeamService")
        except Exception:
            team = None
        seen = {}
        events = (
            Event.query.filter_by(edition_id=edition.id, published=True)
            .order_by(Event.starts_at.asc(), Event.order.asc())
            .all()
        )
        for ev in events:
            for name in self._split_speakers(getattr(ev, "speaker", "")):
                key = name.lower()
                if key in seen:
                    continue
                member = None
                if team is not None:
                    try:
                        member = team.find_by_name(name)
                    except Exception:
                        member = None
                seen[key] = {"name": name, "member": member}
        return list(seen.values())

    def edition_of(self, event):
        """The edition an event belongs to, or None."""
        edition_id = getattr(event, "edition_id", None)
        return self.repository.get_by_id(edition_id) if edition_id else None

    def event_choices(self, user, event=None) -> list:
        """What the events form offers *user* as the edition of *event*,
        None when adding one: None for "No edition", then every edition, as
        narrowed by the listeners of ``event-edition-choices`` (signals.py).
        The edition *event* is in already always stays."""
        from splent_io.splent_feature_editions.signals import event_edition_choices

        choices = [None, *self.list_all()]
        allowed = {_choice_key(choice) for choice in choices}
        for _, answer in event_edition_choices.send(
            None, user=user, choices=list(choices), event=event
        ):
            if answer is not None:
                allowed &= {_choice_key(choice) for choice in answer}
        if event is not None:
            allowed.add(getattr(event, "edition_id", None))
        return [choice for choice in choices if _choice_key(choice) in allowed]

    def adopt_events(self, edition) -> int:
        """Attach every event dated inside the edition's range that has no
        edition yet, and return how many moved. The one-click way to fold an
        existing programme into a freshly created edition (and what the seed
        does after the events feature seeded its own)."""
        if not (edition.starts_on and edition.ends_on):
            return 0
        start = datetime.combine(edition.starts_on, datetime.min.time())
        end = datetime.combine(edition.ends_on, datetime.max.time())
        moved = (
            Event.query.filter(Event.edition_id.is_(None))
            .filter(Event.starts_at.isnot(None))
            .filter(Event.starts_at >= start, Event.starts_at <= end)
            .update({"edition_id": edition.id}, synchronize_session=False)
        )
        db.session.commit()
        return moved or 0

    # ── Writes ──────────────────────────────────────────────────────────
    def save(self, edition: Edition | None, data: dict) -> Edition:
        """Create or update from admin form data, keeping the current flag
        exclusive and the slug unique."""
        is_new = edition is None
        if is_new:
            edition = Edition()
        # Fill the fields BEFORE any query, then add to the session. Adding an
        # empty row first and querying for the slug would autoflush a NULL
        # name and fail at the database.
        for key, value in data.items():
            setattr(edition, key, value)
        if not edition.slug:
            edition.slug = self.unique_slug(
                edition.name or "", exclude_id=None if is_new else edition.id
            )
        if is_new:
            db.session.add(edition)
        db.session.flush()
        if edition.is_current:
            self.repository.clear_current(except_id=edition.id)
        db.session.commit()
        return edition

    def set_current(self, edition: Edition) -> None:
        self.repository.clear_current(except_id=edition.id)
        edition.is_current = True
        db.session.commit()

    def remove(self, edition: Edition) -> None:
        # Events keep existing; the FK is ON DELETE SET NULL, but the ORM
        # session may hold them, so detach explicitly and predictably.
        Event.query.filter(Event.edition_id == edition.id).update(
            {"edition_id": None}, synchronize_session=False
        )
        db.session.delete(edition)
        db.session.commit()

    @staticmethod
    def slugify(value: str) -> str:
        return _slugify(value) or "edition"

    def unique_slug(self, name: str, exclude_id: int | None = None) -> str:
        base = self.slugify(name)
        slug, i = base, 2
        while True:
            q = Edition.query.filter_by(slug=slug)
            if exclude_id:
                q = q.filter(Edition.id != exclude_id)
            if not q.first():
                return slug
            slug, i = f"{base}-{i}", i + 1
