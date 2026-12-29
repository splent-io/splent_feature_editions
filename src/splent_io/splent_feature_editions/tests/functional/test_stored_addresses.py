"""An edition's addresses stay safe in a page.

The edition page and the homepage hero put the registration page in the
href of the Register button, and the edition page and its card put the
image in the src of an img. A javascript: address stored in either would
run in the browser of whoever opens the page or clicks the button. The
admin form refuses such an address, with the reason above the form and
what was typed still in it, and changes nothing. An address stored before
the form checked it, and the addresses other features store that the
edition page draws, a sponsor's website and a speaker's photo, render
through safe_url, as an empty href or src. An https address is saved and
shown as written.
"""

import re
from datetime import date

import pytest
from flask_babel import gettext
from markupsafe import escape

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_editions.models import Edition, EditionSponsor
from splent_io.splent_feature_events.models import Event

TRAP = "javascript:alert(document.cookie)"

REGISTRATION_REFUSED = (
    "The registration address must start with http://, https:// or mailto:, "
    "or be a path on this site."
)
IMAGE_REFUSED = (
    "The image address must start with http:// or https://, or be a path on this site."
)


def _sign_in_admin(test_client):
    with test_client.application.app_context():
        admin_id = (
            UserRepository()
            .create(
                email="addresses-admin-editions@example.com",
                password="analytical",
                active=True,
                role="admin",
            )
            .id
        )
    with test_client.session_transaction() as session:
        session["_user_id"] = str(admin_id)
        session["_fresh"] = True


def _edition(test_client, **columns):
    with test_client.application.app_context():
        edition = Edition(
            **{
                "name": "Days of the test",
                "slug": "days-of-the-test",
                "starts_on": date(2099, 11, 3),
                "ends_on": date(2099, 11, 5),
                "is_current": True,
                "published": True,
                **columns,
            }
        )
        db.session.add(edition)
        db.session.commit()
        return edition.id


def _stored(test_client, edition_id):
    with test_client.application.app_context():
        db.session.remove()
        edition = db.session.get(Edition, edition_id)
        return {
            "name": edition.name,
            "image": edition.image,
            "registration_url": edition.registration_url,
        }


def _message(test_client, text):
    """*text* in the language the product answers in, as the page escapes it."""
    with test_client.application.test_request_context():
        return str(escape(gettext(text)))


def _speaks_spanish(app):
    supported = app.config.get("BABEL_SUPPORTED_LOCALES", [])
    if isinstance(supported, str):
        supported = supported.split(",")
    return "es" in [code.strip() for code in supported]


def _public(test_client, path):
    response = test_client.get(path)
    if response.status_code == 302:
        pytest.skip("the product under test keeps public pages behind a login")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _home(test_client):
    """The home page, or None when no feature of the app under test serves one."""
    if test_client.get("/").status_code == 404:
        return None
    return _public(test_client, "/")


def _register_hrefs(page):
    return re.findall(
        r'<a class="btn btn-primary" href="([^"]*)" target="_blank" rel="noopener">',
        page,
    )


# =====================================================================
# The form refuses a javascript: address
# =====================================================================
@pytest.mark.parametrize(
    "field, message",
    [("registration_url", REGISTRATION_REFUSED), ("image", IMAGE_REFUSED)],
)
def test_a_new_edition_with_a_javascript_address_is_refused(
    test_client, field, message
):
    _sign_in_admin(test_client)

    response = test_client.post(
        "/admin/editions/new",
        data={
            "name": "A trapped edition",
            "venue": "Typed venue",
            "summary": "Typed by hand",
            field: TRAP,
        },
    )

    assert response.status_code == 400
    page = response.get_data(as_text=True)
    assert _message(test_client, message) in page
    # The form is drawn again with what was typed.
    assert 'value="A trapped edition"' in page
    assert 'value="Typed venue"' in page
    assert ">Typed by hand</textarea>" in page
    assert f'value="{TRAP}"' in page
    with test_client.application.app_context():
        assert Edition.query.count() == 0


@pytest.mark.parametrize(
    "field, message",
    [("registration_url", REGISTRATION_REFUSED), ("image", IMAGE_REFUSED)],
)
def test_an_edit_with_a_javascript_address_changes_nothing(test_client, field, message):
    edition_id = _edition(
        test_client,
        registration_url="https://keep.example/register",
        image="/static/keep.png",
    )
    before = _stored(test_client, edition_id)
    _sign_in_admin(test_client)

    response = test_client.post(
        f"/admin/editions/{edition_id}/edit",
        data={
            "name": "Renamed by hand",
            "starts_on": "2099-11-03",
            "published": "on",
            "is_current": "on",
            field: TRAP,
        },
    )

    assert response.status_code == 400
    page = response.get_data(as_text=True)
    assert _message(test_client, message) in page
    assert 'value="Renamed by hand"' in page
    assert f'value="{TRAP}"' in page
    assert _stored(test_client, edition_id) == before


def test_the_refusal_is_in_spanish_for_a_spanish_reader(test_client):
    if not _speaks_spanish(test_client.application):
        pytest.skip("the product under test does not offer Spanish")
    _sign_in_admin(test_client)
    with test_client.session_transaction() as session:
        session["locale"] = "es"

    response = test_client.post(
        "/admin/editions/new", data={"name": "Una trampa", "registration_url": TRAP}
    )

    assert response.status_code == 400
    assert (
        "La dirección de inscripción tiene que empezar por http://, https:// o "
        "mailto:, o ser una ruta de este sitio." in response.get_data(as_text=True)
    )


def test_a_refused_event_keeps_the_edition_that_was_picked(test_client):
    """The events form shows a refused save again, and the edition
    selector this feature adds to it keeps the edition picked."""
    first = _edition(test_client, slug="first-edition", name="First edition")
    second = _edition(
        test_client, slug="second-edition", name="Second edition", is_current=False
    )
    _sign_in_admin(test_client)

    response = test_client.post(
        "/admin/events/new",
        data={"title": "A trapped talk", "edition_id": str(second), "link": TRAP},
    )

    assert response.status_code == 400
    page = response.get_data(as_text=True)
    assert f'<option value="{second}" selected>Second edition</option>' in page
    assert f'<option value="{first}" >First edition</option>' in page
    with test_client.application.app_context():
        assert Event.query.count() == 0


# =====================================================================
# Safe addresses are saved as written
# =====================================================================
def test_a_new_edition_with_https_addresses_is_saved(test_client):
    _sign_in_admin(test_client)

    response = test_client.post(
        "/admin/editions/new",
        data={
            "name": "A safe edition",
            "registration_url": "https://forms.example/register",
            "image": "/static/uploads/poster.jpg",
            "published": "on",
        },
    )

    assert response.status_code == 302
    with test_client.application.app_context():
        edition = Edition.query.filter_by(name="A safe edition").one()
        assert edition.registration_url == "https://forms.example/register"
        assert edition.image == "/static/uploads/poster.jpg"


def test_an_edit_with_an_https_address_is_saved(test_client):
    edition_id = _edition(test_client, registration_url="https://old.example")
    _sign_in_admin(test_client)

    response = test_client.post(
        f"/admin/editions/{edition_id}/edit",
        data={
            "name": "Days of the test",
            "starts_on": "2099-11-03",
            "published": "on",
            "is_current": "on",
            "registration_url": "https://new.example/register",
        },
    )

    assert response.status_code == 302
    assert (
        _stored(test_client, edition_id)["registration_url"]
        == "https://new.example/register"
    )


# =====================================================================
# A stored address renders through safe_url
# =====================================================================
def test_a_stored_javascript_registration_page_renders_empty(test_client):
    _edition(test_client, registration_url=TRAP, image="javascript:alert(2)")

    detail = _public(test_client, "/editions/days-of-the-test")
    home = _home(test_client)
    archive = _public(test_client, "/editions")

    assert _register_hrefs(detail) == [""]
    if home is not None:
        assert _register_hrefs(home) == [""]
    assert '<img class="edition-detail__image" src="" alt=""' in detail
    assert '<img class="card__img" src="" alt="">' in archive
    for page in (detail, home or "", archive):
        assert "javascript:alert" not in page


def test_a_stored_https_registration_page_renders_as_written(test_client):
    _edition(
        test_client,
        registration_url="https://forms.example/register",
        image="https://cdn.example.org/poster.jpg",
    )

    detail = _public(test_client, "/editions/days-of-the-test")
    home = _home(test_client)

    assert _register_hrefs(detail) == ["https://forms.example/register"]
    if home is not None:
        assert _register_hrefs(home) == ["https://forms.example/register"]
    assert 'src="https://cdn.example.org/poster.jpg"' in detail


def test_a_sponsor_website_stored_as_javascript_renders_empty(test_client):
    partners = pytest.importorskip("splent_io.splent_feature_partners.models")
    edition_id = _edition(test_client)
    with test_client.application.app_context():
        partner = partners.Partner(name="Trap Corp", link=TRAP, active=True)
        safe = partners.Partner(
            name="Safe Corp", link="https://safe.example", active=True
        )
        db.session.add_all([partner, safe])
        db.session.commit()
        db.session.add_all(
            [
                EditionSponsor(edition_id=edition_id, partner_id=partner.id, order=1),
                EditionSponsor(edition_id=edition_id, partner_id=safe.id, order=2),
            ]
        )
        db.session.commit()

    page = _public(test_client, "/editions/days-of-the-test")

    assert 'href="" target="_blank" rel="noopener" title="Trap Corp"' in page
    assert (
        'href="https://safe.example" target="_blank" rel="noopener" title="Safe Corp"'
        in page
    )
    assert "javascript:alert" not in page


def test_a_speaker_photo_stored_as_javascript_renders_empty(test_client):
    team = pytest.importorskip("splent_io.splent_feature_team.models")
    edition_id = _edition(test_client)
    with test_client.application.app_context():
        if not db.inspect(db.engine).has_table(team.TeamMember.__tablename__):
            pytest.skip("team is installed but not part of this app")
        db.session.add(
            team.TeamMember(
                name="Ada Lovelace",
                slug="ada-lovelace",
                photo="javascript:alert(3)",
                published=True,
            )
        )
        db.session.add(
            Event(
                title="A talk by Ada",
                slug="a-talk-by-ada",
                speaker="Ada Lovelace",
                edition_id=edition_id,
                published=True,
            )
        )
        db.session.commit()

    page = _public(test_client, "/editions/days-of-the-test")

    assert '<img class="edition-speaker__photo" src="" alt=""' in page
    assert "javascript:alert" not in page
