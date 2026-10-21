"""What templates see as ``editions``.

One lazy object per request, handed to every template through
``inject_context_vars``. It answers questions (which edition is current, the
programme of one, the edition of an event) only when a template asks, so a
page that never mentions editions costs no query. What this feature adds to
the events pages (see hooks.py) and the homepage hero read from it; the
feature's own pages get the same object plus explicit view context.

``current_context()`` hands out that object, one per request, so the page
and every hook callback rendered for it share what has been looked up.
"""

from __future__ import annotations

from datetime import date

from splent_framework.services.service_locator import service_proxy

try:
    from flask_babel import format_date
    from flask_babel import gettext as _
except Exception:  # pragma: no cover - babel is part of the framework

    def _(s, **kw):
        return s % kw if kw else s

    def format_date(d, fmt=None):
        return d.isoformat()


_MISSING = object()


class EditionsContext:
    def __init__(self):
        self._service = service_proxy("EditionsService")
        self._current = _MISSING
        self._names: dict | None = None

    # ── Editions ────────────────────────────────────────────────────────
    @property
    def current(self):
        if self._current is _MISSING:
            try:
                self._current = self._service.current()
            except Exception:
                self._current = None
        return self._current

    @property
    def past(self):
        try:
            return self._service.past(self.current)
        except Exception:
            return []

    @property
    def all(self):
        """Every edition, drafts included (admin forms)."""
        try:
            return self._service.list_all()
        except Exception:
            return []

    def event_choices(self, event=None):
        """What the events form offers the signed-in account as the edition
        of *event*: None for "No edition", then editions, as narrowed for
        that account (EditionsService.event_choices).

        When narrowing fails, a listener of ``event-edition-choices`` that
        raises for instance, the error is logged and the selector offers
        what it offers with no listener, "No edition" and every edition, so
        the site administrator keeps every choice and a narrowing feature
        still checks the save. Nothing when the editions themselves cannot
        be read, so the form offers no destination by mistake."""
        from flask import current_app
        from flask_login import current_user

        try:
            return self._service.event_choices(
                current_user._get_current_object(), event
            )
        except Exception:
            current_app.logger.exception(
                "The edition selector of the events form could not be "
                "narrowed; it offers every edition"
            )
        try:
            return [None, *self._service.list_all()]
        except Exception:
            current_app.logger.exception(
                "The edition selector of the events form could not read "
                "the editions; it offers none"
            )
            return []

    def name_of(self, edition_id):
        """Edition name by id, resolved once per request (admin lists)."""
        if not edition_id:
            return ""
        if self._names is None:
            self._names = {e.id: e.name for e in self.all}
        return self._names.get(edition_id, "")

    def of_event(self, event):
        try:
            return self._service.edition_of(event)
        except Exception:
            return None

    # ── Programme ───────────────────────────────────────────────────────
    def programme(self, edition):
        try:
            return self._service.programme(edition)
        except Exception:
            return []

    def photos(self, edition):
        try:
            return self._service.photos(edition)
        except Exception:
            return []

    def event_count(self, edition) -> int:
        try:
            return self._service.event_count(edition)
        except Exception:
            return 0

    def sponsors(self, edition):
        try:
            return self._service.sponsors(edition)
        except Exception:
            return []

    def speakers(self, edition):
        try:
            return self._service.speakers(edition)
        except Exception:
            return []

    def posters(self, edition):
        try:
            return self._service.posters(edition)
        except Exception:
            return []

    def news(self, edition, limit: int = 6):
        """The edition's news, when the product installs the post feature and
        a category shares this edition's slug (that is how the archive import
        filed them). Returns ``{"posts", "total", "url"}`` or None, so the
        edition page shows a News section only when there is something to
        show and stays decoupled from the post feature otherwise."""
        try:
            from flask import current_app, url_for

            if "post.category" not in current_app.view_functions:
                return None
            post_service = service_proxy("PostService")
            cat = post_service.get_category_by_slug(edition.slug)
            if cat is None:
                return None
            page = post_service.published_page_by_category(cat, 1, limit)
            if not page.total:
                return None
            return {
                "posts": page.items,
                "total": page.total,
                "url": url_for("post.category", slug=edition.slug),
            }
        except Exception:
            return None

    def countdown_target(self, edition) -> str:
        try:
            return self._service.countdown_target(edition)
        except Exception:
            return ""

    def is_over(self, edition) -> bool:
        try:
            return self._service.is_over(edition)
        except Exception:
            return False

    # ── Calendar copy ───────────────────────────────────────────────────
    @staticmethod
    def date_range(edition) -> str:
        """The edition's dates as people write them, in the active locale.

        The patterns are translatable strings, so a language decides its own
        shape ("3 to 6 November 2025", "3 al 6 de noviembre de 2025") rather
        than one layout being forced on all of them.
        """
        start, end = edition.starts_on, edition.ends_on
        if not start:
            return ""
        full = _("d MMMM yyyy")
        if not end or end == start:
            return format_date(start, full)
        if start.year == end.year and start.month == end.month:
            first = format_date(start, "d")
        elif start.year == end.year:
            first = format_date(start, _("d MMMM"))
        else:
            first = format_date(start, full)
        return _("%(start)s to %(end)s", start=first, end=format_date(end, full))

    @staticmethod
    def day_label(day: date | None, over: bool = False) -> str:
        """Heading for one day of the programme. Undated slots read as
        "to be announced" while the edition is ahead and as "date not
        recorded" once it is history."""
        if day is None:
            return _("Date not recorded") if over else _("Date to be announced")
        return format_date(day, _("EEEE d MMMM")).capitalize()

    @staticmethod
    def time_range(event) -> str:
        if not event.starts_at:
            return ""
        # A start at midnight with no end is a day-only date (the source
        # gave the day, not the hour): shown as all day, not as 00:00.
        if (
            event.starts_at.hour == 0
            and event.starts_at.minute == 0
            and not event.ends_at
        ):
            return ""
        start = event.starts_at.strftime("%H:%M")
        if event.ends_at and event.ends_at.date() == event.starts_at.date():
            return f"{start} - {event.ends_at.strftime('%H:%M')}"
        return start


_REQUEST_KEY = "splent.editions.context"


def current_context() -> EditionsContext:
    """The request's ``EditionsContext``, created on first use.

    Kept in the WSGI environ rather than ``flask.g`` because an application
    context can outlive one request (a test client inside ``app_context()``,
    the console), and a cached current edition must not leak into the next
    request. Outside a request each call gets a fresh object.
    """
    from flask import has_request_context, request

    if not has_request_context():
        return EditionsContext()
    ctx = request.environ.get(_REQUEST_KEY)
    if ctx is None:
        ctx = request.environ[_REQUEST_KEY] = EditionsContext()
    return ctx
