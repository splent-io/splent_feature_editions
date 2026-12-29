"""Template hooks for splent_feature_editions.

* ``layout.authenticated_sidebar``: admin sidebar link to the editions screen,
  for the accounts the screen lets in.
* ``home.hero``: the homepage hero, owned by the current edition. Instead of
  the product hardcoding "Edition XIV, 3 to 5 November" in its config, the
  hero reads the current edition (dates, venue, countdown, registration) and
  changes when an administrator flags the next one. The shell (public) draws
  its own hero only when nothing contributes here.

What editions adds to the events pages, through the slots events opens
instead of copies of its templates:

* ``events.list.title``, ``events.list.hero``, ``events.list.content``: with a
  current edition, /events is that edition's programme, day by day, and
  points at the archive for the rest. Without one the callbacks return ""
  and events renders its own card grid, so the page never goes blank between
  installing the feature and creating the first edition.
* ``events.detail.before_meta``: the edition an event belongs to, linking to
  that edition's page.
* ``events.admin.list.actions``: buttons to the editions screens, each for
  the accounts its screen lets in.
* ``events.admin.list.event_meta``: the edition of each event as a badge.
* ``events.admin.form.fields``: the edition selector.
"""

from flask import render_template, request, url_for
from flask_babel import gettext as _
from markupsafe import Markup, escape

from splent_framework.decorators.decorators import has_role
from splent_framework.hooks.template_hooks import register_template_hook
from splent_framework.services.service_locator import service_proxy

from splent_io.splent_feature_editions.context import current_context
from splent_framework.roles import PANEL_ROLES


def editions_admin_link():
    """Sidebar entry for the Editions management screen.

    Drawn for the accounts the screen lets in. Asking with the endpoint the
    link opens makes it follow an access policy another feature registers.
    """
    if not has_role(*PANEL_ROLES, endpoint="editions.admin_index"):
        return ""
    active = (
        "active"
        if request.endpoint and request.endpoint.startswith("editions.admin")
        else ""
    )
    return (
        f'<li class="sidebar-item {active}">'
        f'<a class="sidebar-link" href="{url_for("editions.admin_index")}">'
        '<i class="align-middle" data-feather="layers"></i> '
        f'<span class="align-middle">{_("Editions")}</span>'
        "</a>"
        "</li>"
    )


def editions_home_hero():
    """The current edition as the homepage hero, on the homepage only.

    Returns "" when there is no edition yet, so the shell keeps its own hero
    and installing the feature before creating an edition changes nothing.
    """
    if request.endpoint != "public.index":
        return ""
    try:
        service = service_proxy("EditionsService")
        edition = service.current()
    except Exception:
        return ""
    if edition is None:
        return ""
    return Markup(
        render_template(
            "editions/hooks/home_hero.html",
            edition=edition,
            countdown_target=service.countdown_target(edition),
            is_over=service.is_over(edition),
            has_programme=service.event_count(edition) > 0,
        )
    )


def editions_home_section():
    """Past editions as a row of cards on the homepage, so the archive is one
    click away from the landing. Nothing when there is no past edition."""
    if request.endpoint != "public.index":
        return ""
    try:
        service = service_proxy("EditionsService")
        current = service.current()
        past = service.past(current)
    except Exception:
        return ""
    if not past:
        return ""
    return Markup(
        render_template("editions/hooks/home_section.html", past=past, current=current)
    )


def _render(template, **context):
    """A partial under templates/editions/hooks, sharing the request's
    editions context with the page it lands in."""
    return Markup(
        render_template(
            f"editions/hooks/{template}", editions=current_context(), **context
        )
    )


def events_list_title():
    current = current_context().current
    return escape(current.name) if current else ""


def events_list_hero():
    current = current_context().current
    return _render("events_list_hero.html", current=current) if current else ""


def events_list_content():
    current = current_context().current
    return _render("events_list_content.html", current=current) if current else ""


def event_edition(event):
    edition = current_context().of_event(event)
    return _render("event_detail_edition.html", edition=edition) if edition else ""


def events_admin_actions():
    """The buttons to the editions screens. The one that adds an edition is
    drawn for the accounts that screen lets in, asked with its endpoint so
    an access policy for it answers here too."""
    return _render(
        "events_admin_actions.html",
        may_add_edition=has_role(*PANEL_ROLES, endpoint="editions.admin_new"),
    )


def event_edition_badge(event):
    name = current_context().name_of(getattr(event, "edition_id", None))
    if not name:
        return ""
    return Markup(' · <span class="badge bg-light text-dark border">{}</span>').format(
        name
    )


def event_edition_field(event):
    return _render("events_admin_form_fields.html", event=event)


register_template_hook("layout.authenticated_sidebar", editions_admin_link)
register_template_hook("home.hero", editions_home_hero)
register_template_hook("home.section", editions_home_section, order=25)
register_template_hook("events.list.title", events_list_title)
register_template_hook("events.list.hero", events_list_hero)
register_template_hook("events.list.content", events_list_content)
register_template_hook("events.detail.before_meta", event_edition)
register_template_hook("events.admin.list.actions", events_admin_actions)
register_template_hook("events.admin.list.event_meta", event_edition_badge)
register_template_hook("events.admin.form.fields", event_edition_field)
