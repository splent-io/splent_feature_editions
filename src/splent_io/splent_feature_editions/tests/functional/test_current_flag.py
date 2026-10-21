"""The edition form offers the current edition flag to the accounts that may
set the current edition.

The form asks has_role about admin_set_current, the screen that does only
that, so the roles decide when no other feature has a say, and an access
policy registered for that screen decides when one does. An account the
policy refuses is shown the flag without being able to change it, and a
hidden field sends the flag as it is, so saving the form keeps it. The views
are dispatched without the hooks other features run before them and with no
other feature's policy, so these tests check this feature in any product.
"""

from html.parser import HTMLParser

import pytest
from flask_login import login_user

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_editions.models import Edition


class _Flag(HTMLParser):
    """The current edition checkbox of the form and the hidden field that
    stands in for it."""

    def __init__(self):
        super().__init__()
        self.checkbox = None
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag != "input":
            return
        if attrs.get("id") == "is_current":
            self.checkbox = attrs
        elif attrs.get("type") == "hidden" and attrs.get("name") == "is_current":
            self.hidden = attrs


def _refuse_setting_the_current_edition(user, endpoint, view_args):
    return False if endpoint == "editions.admin_set_current" else None


def _page(test_client, role, url):
    """The page the view draws for an account of *role*, with no other
    feature's hook run before it."""
    app = test_client.application
    with app.app_context():
        user = UserRepository().create(
            email=f"flag-{role}-editions@example.com",
            password="analytical",
            active=True,
            role=role,
        )
        user_id = user.id
    with app.test_request_context(url):
        login_user(db.session.get(User, user_id))
        response = app.make_response(app.dispatch_request())
    assert response.status_code == 200
    flag = _Flag()
    flag.feed(response.get_data(as_text=True))
    assert flag.checkbox is not None, "the form draws no current edition flag"
    return flag


def _edition_url(test_client, is_current):
    with test_client.application.app_context():
        edition = Edition(
            name="An edition of the flag",
            slug="edition-of-the-flag",
            is_current=is_current,
        )
        db.session.add(edition)
        db.session.commit()
        return f"/admin/editions/{edition.id}/edit"


@pytest.mark.usefixtures("no_access_policies")
@pytest.mark.parametrize("role", ["staff", "admin"])
@pytest.mark.parametrize("screen", ["new", "current", "other"])
def test_a_panel_account_changes_the_flag(test_client, role, screen):
    if screen == "new":
        url = "/admin/editions/new"
    else:
        url = _edition_url(test_client, screen == "current")
    flag = _page(test_client, role, url)
    assert "disabled" not in flag.checkbox
    assert flag.checkbox.get("name") == "is_current"
    assert ("checked" in flag.checkbox) is (screen == "current")
    assert flag.hidden is None


@pytest.mark.usefixtures("no_access_policies")
@pytest.mark.parametrize("is_current", [True, False])
def test_a_policy_that_refuses_the_current_edition_screen_locks_the_flag(
    test_client, is_current
):
    register_access_policy("editions.admin", _refuse_setting_the_current_edition)
    flag = _page(test_client, "staff", _edition_url(test_client, is_current))
    assert "disabled" in flag.checkbox
    assert "name" not in flag.checkbox
    assert ("checked" in flag.checkbox) is is_current
    # The flag is sent as it is, so saving the form keeps it.
    assert (flag.hidden is not None) is is_current
