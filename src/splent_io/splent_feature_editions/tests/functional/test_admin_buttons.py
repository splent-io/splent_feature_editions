"""A button to an editions screen is drawn for the accounts that screen lets in.

"+ Add edition", "Set current" and the delete button of the editions list,
and "+ New edition" in the events admin header, ask has_role with the
endpoint they open, as the screens' own gate does, so an access policy that
closes one of those screens to an account hides its button too. The views
are dispatched without the hooks other features run before them and with no
other feature's policy, so these tests check this feature in any product.
"""

from datetime import date
from html.parser import HTMLParser

import pytest
from flask_login import login_user

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_editions.models import Edition

SITE_LEVEL = {
    "editions.admin_new",
    "editions.admin_set_current",
    "editions.admin_delete",
}


class _Buttons(HTMLParser):
    """Where the page's links and forms lead."""

    def __init__(self):
        super().__init__()
        self.links = set()
        self.forms = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.links.add(attrs["href"])
        elif tag == "form" and attrs.get("action"):
            self.forms.add(attrs["action"])


def _refuse_the_site_level_screens(user, endpoint, view_args):
    return False if endpoint in SITE_LEVEL else None


def _account(app, role):
    with app.app_context():
        return (
            UserRepository()
            .create(
                email=f"buttons-{role}-editions@example.com",
                password="analytical",
                active=True,
                role=role,
            )
            .id
        )


def _editions(app):
    """Edition A, flagged as current, and edition B."""
    with app.app_context():
        ids = {}
        for key, year in (("A", 2078), ("B", 2079)):
            edition = Edition(
                name=f"Edition {key}",
                slug=f"buttons-edition-{key.lower()}",
                starts_on=date(year, 11, 1),
                ends_on=date(year, 11, 3),
                is_current=key == "A",
                published=True,
            )
            db.session.add(edition)
            db.session.commit()
            ids[key] = edition.id
        return ids


def _list(test_client, role):
    """The editions list as the view draws it for an account of *role*."""
    app = test_client.application
    user_id = _account(app, role)
    with app.test_request_context("/admin/editions"):
        login_user(db.session.get(User, user_id))
        response = app.make_response(app.dispatch_request())
    assert response.status_code == 200
    buttons = _Buttons()
    buttons.feed(response.get_data(as_text=True))
    return buttons


@pytest.mark.usefixtures("no_access_policies")
@pytest.mark.parametrize("role", ["staff", "admin"])
def test_a_panel_account_gets_every_button(test_client, role):
    ids = _editions(test_client.application)
    buttons = _list(test_client, role)
    assert "/admin/editions/new" in buttons.links
    # Set current for the edition that is not current already.
    assert f"/admin/editions/{ids['B']}/current" in buttons.forms
    assert f"/admin/editions/{ids['A']}/current" not in buttons.forms
    for key in ("A", "B"):
        assert f"/admin/editions/{ids[key]}/delete" in buttons.forms


@pytest.mark.usefixtures("no_access_policies")
def test_a_policy_that_closes_a_screen_hides_its_button(test_client):
    register_access_policy("editions.admin", _refuse_the_site_level_screens)
    ids = _editions(test_client.application)
    buttons = _list(test_client, "staff")
    assert "/admin/editions/new" not in buttons.links
    for key in ("A", "B"):
        assert f"/admin/editions/{ids[key]}/current" not in buttons.forms
        assert f"/admin/editions/{ids[key]}/delete" not in buttons.forms
        # The screens the policy leaves open keep their buttons.
        assert f"/admin/editions/{ids[key]}/edit" in buttons.links


@pytest.mark.usefixtures("no_access_policies")
def test_the_policy_is_asked_about_each_edition(test_client):
    ids = _editions(test_client.application)

    def refuse_removing_a(user, endpoint, view_args):
        if endpoint == "editions.admin_delete":
            return False if view_args.get("edition_id") == ids["A"] else None
        return None

    register_access_policy("editions.admin", refuse_removing_a)
    buttons = _list(test_client, "staff")
    assert f"/admin/editions/{ids['A']}/delete" not in buttons.forms
    assert f"/admin/editions/{ids['B']}/delete" in buttons.forms


@pytest.mark.usefixtures("no_access_policies")
@pytest.mark.parametrize("refused", [False, True])
def test_the_events_header_offers_a_new_edition_to_who_may_add_one(
    test_client, refused
):
    from splent_io.splent_feature_editions.hooks import events_admin_actions

    app = test_client.application
    user_id = _account(app, "staff")
    if refused:
        register_access_policy("editions.admin", _refuse_the_site_level_screens)
    with app.test_request_context("/admin/events"):
        login_user(db.session.get(User, user_id))
        buttons = _Buttons()
        buttons.feed(str(events_admin_actions()))
    assert "/admin/editions" in buttons.links
    assert ("/admin/editions/new" in buttons.links) is not refused
