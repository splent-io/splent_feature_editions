"""The edition form shows the messages flashed on the way back to it.

A save the view sends back to the form, one without a name for instance, or
one a feature that checks the save first sends back, says why on the form
it lands on, since the panel's layout draws no flashed message of its own.
"""

import pytest
from markupsafe import escape

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_editions.models import Edition


def _admin(test_client):
    with test_client.application.app_context():
        admin_id = (
            UserRepository()
            .create(
                email="messages-admin-editions@example.com",
                password="analytical",
                active=True,
                role="admin",
            )
            .id
        )
    with test_client.session_transaction() as session:
        session["_user_id"] = str(admin_id)
        session["_fresh"] = True


def _edit_url(test_client):
    with test_client.application.app_context():
        edition = Edition(name="An edition with a name", slug="messages-edition")
        db.session.add(edition)
        db.session.commit()
        return f"/admin/editions/{edition.id}/edit"


@pytest.mark.parametrize("screen", ["new", "edit"])
def test_a_save_without_a_name_says_why_on_the_form(test_client, screen):
    _admin(test_client)
    url = "/admin/editions/new" if screen == "new" else _edit_url(test_client)
    response = test_client.post(url, data={"name": ""})
    assert response.status_code == 302
    assert response.headers["Location"].endswith(url)
    with test_client.session_transaction() as session:
        flashed = [message for _, message in session.get("_flashes", [])]
    assert flashed
    page = test_client.get(url).get_data(as_text=True)
    for message in flashed:
        assert str(escape(message)) in page
