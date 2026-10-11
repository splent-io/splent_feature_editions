from splent_framework.blueprints.base_blueprint import create_blueprint
from splent_framework.nav.nav_registry import register_nav_item
from splent_framework.refinement import refine_model
from splent_framework.services.service_locator import register_service

from splent_io.splent_feature_editions.models import EventEditionMixin
from splent_io.splent_feature_editions.services import EditionsService

# What editions adds to the events pages goes through the slots events opens
# (see hooks.py), not through copies of its templates.
editions_bp = create_blueprint(__name__)


def init_feature(app):
    from splent_framework.assets.asset_registry import register_asset

    # Events gain an edition (Event.edition_id). The framework applies the
    # declared mixin while loading events; calling it here as well keeps the
    # feature correct when loaded on its own (tests, console) and is a no-op
    # the second time.
    refine_model("Event", EventEditionMixin)
    register_service(app, "EditionsService", EditionsService)
    label = app.config.get("EDITIONS_NAV_LABEL", "") or "Editions"
    # The entry is the archive; its dropdown lists every published edition,
    # current first, resolved on each render so a new edition appears in
    # the header the moment an administrator publishes it.
    register_nav_item(
        key="editions",
        label=label,
        href="/editions",
        order=12,
        children=_nav_children,
    )
    # Programme by day, edition cards, edition hero. Token-driven; styled by
    # the active skin. order=110 so it layers after events.css.
    register_asset(
        "css", "editions.assets", order=110, subfolder="css", filename="editions.css"
    )


def _nav_children():
    from flask import url_for

    from splent_framework.services.service_locator import service_proxy

    service = service_proxy("EditionsService")
    current = service.current()
    items = []
    if current is not None:
        items.append(
            {
                "label": current.name,
                "href": url_for("editions.detail", slug=current.slug),
                "current": True,
            }
        )
    for edition in service.past(current):
        items.append(
            {
                "label": edition.name,
                "href": url_for("editions.detail", slug=edition.slug),
            }
        )
    return items


def inject_context_vars(app):
    from splent_io.splent_feature_editions.context import current_context

    return {"editions": current_context()}
