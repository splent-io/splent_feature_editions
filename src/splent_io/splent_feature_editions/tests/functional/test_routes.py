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
