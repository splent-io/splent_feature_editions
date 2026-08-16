"""Template hooks for splent_feature_editions.

* ``layout.authenticated_sidebar``: admin sidebar link to the editions screen.
* ``home.hero``: the homepage hero, owned by the current edition. Instead of
  the product hardcoding "Edition XIV, 3 to 5 November" in its config, the
  hero reads the current edition (dates, venue, countdown, registration) and
  changes when an administrator flags the next one. The shell (public) draws
  its own hero only when nothing contributes here.
"""

from flask import render_template, request, url_for
from markupsafe import Markup

from splent_framework.hooks.template_hooks import register_template_hook
from splent_framework.services.service_locator import service_proxy


def editions_admin_link():
    active = (
        "active"
        if request.endpoint and request.endpoint.startswith("editions.admin")
        else ""
    )
    return (
        f'<li class="sidebar-item {active}">'
        f'<a class="sidebar-link" href="{url_for("editions.admin_index")}">'
        '<i class="align-middle" data-feather="layers"></i> '
        '<span class="align-middle">Editions</span>'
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


register_template_hook("layout.authenticated_sidebar", editions_admin_link)
register_template_hook("home.hero", editions_home_hero)
register_template_hook("home.section", editions_home_section, order=25)
