"""A save without a name brings the form back with what was typed."""

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_editions.models import Edition


@pytest.fixture
def admin(test_client, no_access_policies):
    with test_client.application.app_context():
        user_id = (
            UserRepository()
            .create(
                email="screens-editions@example.com",
                password="analytical",
                active=True,
                role="admin",
            )
            .id
        )
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True
    return test_client


@pytest.mark.parametrize("screen", ["new", "edit"])
def test_a_refused_save_keeps_what_was_typed(admin, screen):
    with admin.application.app_context():
        item = Edition(name="Stored", slug="stored")
        db.session.add(item)
        db.session.commit()
        path = f"{item.id}/edit" if screen == "edit" else "new"

    response = admin.post(
        f"/admin/editions/{path}", data={"name": "", "summary": "Typed at length"}
    )

    assert response.status_code == 400
    assert "Typed at length" in response.get_data(as_text=True)
    with admin.application.app_context():
        assert Edition.query.one().name == "Stored"
