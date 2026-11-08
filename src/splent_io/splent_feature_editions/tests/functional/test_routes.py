"""
Functional tests for splent_feature_editions.

HTTP through the Flask test client: the archive, an edition page, the
edition-aware programme at /events and the homepage hero.
"""

from datetime import date, datetime

import pytest

from splent_framework.db import db
from splent_io.splent_feature_editions.models import Edition
from splent_io.splent_feature_events.models import Event


def _seed(app):
    with app.app_context():
        past = Edition(
            name="Days XIII",
            slug="days-xiii",
            starts_on=date(2025, 11, 3),
            ends_on=date(2025, 11, 6),
            venue="ETSII",
        )
        current = Edition(
            name="Days XIV",
            slug="days-xiv",
            starts_on=date(2099, 11, 3),
            ends_on=date(2099, 11, 5),
            is_current=True,
            registration_url="https://example.org/register",
        )
        draft = Edition(name="Secret", slug="secret", published=False)
        db.session.add_all([past, current, draft])
        db.session.commit()
        db.session.add(
            Event(
                title="Old keynote",
                slug="old-keynote",
                starts_at=datetime(2025, 11, 4, 9, 0),
                edition_id=past.id,
                room="A2.16",
            )
        )
        db.session.add(
            Event(
                title="Future workshop",
                slug="future-workshop",
                starts_at=datetime(2099, 11, 4, 10, 0),
                edition_id=current.id,
            )
        )
        db.session.commit()


def _get(test_client, path):
    response = test_client.get(path)
    if response.status_code == 302:
        pytest.skip("the product under test keeps public pages behind a login")
    if path == "/" and response.status_code == 404:
        pytest.skip("no feature of the app under test serves a home page")
    return response


def test_index_is_reachable(test_client):
    response = test_client.get("/editions")
    assert response.status_code in (200, 302)


def test_archive_lists_current_and_past_but_not_drafts(test_client):
    _seed(test_client.application)
    html = _get(test_client, "/editions").data.decode()
    assert "Days XIV" in html
    assert "Days XIII" in html
    assert "Secret" not in html


def test_edition_page_shows_its_programme_and_drafts_are_404(test_client):
    _seed(test_client.application)
    html = _get(test_client, "/editions/days-xiii").data.decode()
    assert "Old keynote" in html
    assert "A2.16" in html
    assert test_client.get("/editions/secret").status_code == 404
    assert test_client.get("/editions/nope").status_code == 404


def test_events_page_is_the_current_programme(test_client):
    _seed(test_client.application)
    html = _get(test_client, "/events").data.decode()
    assert "Days XIV" in html
    assert "Future workshop" in html
    assert "Old keynote" not in html


def test_home_hero_is_the_current_edition(test_client):
    _seed(test_client.application)
    html = _get(test_client, "/").data.decode()
    assert "Days XIV" in html
    assert "https://example.org/register" in html
    assert 'class="countdown"' in html


# ── What editions adds to the events pages, through events' slots ───────
#
# Editions used to ship near copies of four events templates. It now fills
# the slots events opens, so these pages keep events' own templates and
# change with them.


@pytest.fixture
def admin_client(test_client):
    """The test client signed in as an admin, a role the events admin lets in."""
    auth = pytest.importorskip("splent_io.splent_feature_auth.models")
    app = test_client.application
    with app.app_context():
        user = auth.User(email="editions-admin@example.com", active=True, role="admin")
        user.set_password("secret")
        db.session.add(user)
        db.session.commit()
    test_client.post(
        "/login",
        data={"email": "editions-admin@example.com", "password": "secret"},
        follow_redirects=True,
    )
    if test_client.get("/admin/events").status_code != 200:
        pytest.skip("the product under test does not sign in through /login")
    return test_client


def _event_id(app, slug):
    with app.app_context():
        return Event.query.filter_by(slug=slug).one().id


def test_feature_ships_no_copy_of_the_events_templates():
    from pathlib import Path

    import splent_io.splent_feature_editions as feature

    templates = Path(feature.__file__).parent / "templates"
    assert not (templates / "events").exists()


def test_events_page_is_titled_after_the_current_edition(test_client):
    _seed(test_client.application)
    html = _get(test_client, "/events").data.decode()
    title = html.split("<title>", 1)[1].split("</title>", 1)[0]
    assert title.strip().split(" ")[:2] == ["Days", "XIV"]
    assert 'class="card-grid"' not in html


def test_events_page_without_editions_is_the_base_card_grid(test_client):
    html = _get(test_client, "/events").data.decode()
    assert 'class="card-grid"' in html
    assert 'class="programme' not in html


def test_event_page_names_its_edition_above_the_meta(test_client):
    _seed(test_client.application)
    html = _get(test_client, "/events/old-keynote").data.decode()
    line = (
        '<p class="event-detail__edition"><a href="/editions/days-xiii">Days XIII</a>'
    )
    assert line in html
    assert html.index(line) < html.index('class="event-meta"')


def test_admin_events_list_links_editions_and_badges_each_event(admin_client):
    _seed(admin_client.application)
    html = admin_client.get("/admin/events").data.decode()
    assert 'class="d-flex gap-2"' in html
    assert 'href="/admin/editions"' in html
    assert "+ New edition" in html
    assert '<span class="badge bg-light text-dark border">Days XIII</span>' in html


def test_admin_event_form_offers_every_edition(admin_client):
    _seed(admin_client.application)
    html = admin_client.get("/admin/events/new").data.decode()
    assert '<select name="edition_id" class="form-select">' in html
    assert "Secret (draft)" in html
    assert html.index('name="edition_id"') < html.index('name="speaker"')


def test_admin_event_form_selects_the_event_edition(admin_client):
    app = admin_client.application
    _seed(app)
    event_id = _event_id(app, "old-keynote")
    with app.app_context():
        past_id = Edition.query.filter_by(slug="days-xiii").one().id
    html = admin_client.get(f"/admin/events/{event_id}/edit").data.decode()
    assert f'<option value="{past_id}" selected>Days XIII</option>' in html
