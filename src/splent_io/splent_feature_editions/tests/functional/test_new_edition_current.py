"""A new edition does not become current for an account that may not say
which edition is current.

With no published edition flagged, the site shows the published edition
that starts last, so a new published edition can take over by its dates
alone, without the flag the form locks. For an account that has_role
refuses admin_set_current, admin_new works out with nothing saved whether
the new edition would be current, and then saves nothing and sends the
save back to the form with the reason, as a save of the edit form that
would move the current edition is sent back. A draft, an edition that
starts earlier, or one added while a published edition is flagged, is
saved. The views are dispatched without the hooks other features run before
them, with a policy of the test's own or none, so these tests check this
feature whatever policy decides.
"""

from datetime import date

import pytest
from flask import get_flashed_messages
from flask_babel import gettext
from flask_login import login_user
from markupsafe import escape

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_editions.models import Edition
from splent_io.splent_feature_editions.services import EditionsService

pytestmark = pytest.mark.usefixtures("no_access_policies")

REFUSED = (
    "Nothing was saved. Published as it is, this edition would be the current "
    "one, and your account does not change which edition is current. Save it "
    "as a draft instead."
)


def _refuse_setting_the_current_edition(user, endpoint, view_args):
    return False if endpoint == "editions.admin_set_current" else None


def _setup(app, editions):
    """The editions asked, as (key, year, flagged), and a panel account with
    the staff role."""
    with app.app_context():
        ids = {}
        for key, year, flagged in editions:
            edition = Edition(
                name=f"Edition {key}",
                slug=f"new-current-edition-{key.lower()}",
                starts_on=date(year, 11, 1),
                ends_on=date(year, 11, 3),
                published=True,
                is_current=flagged,
            )
            db.session.add(edition)
            db.session.commit()
            ids[key] = edition.id
        ids["staff"] = (
            UserRepository()
            .create(
                email="new-current-staff-editions@example.com",
                password="analytical",
                active=True,
                role="staff",
            )
            .id
        )
        return ids


def _post(app, user_id, form):
    """The response to a POST of *form* to the new edition form, for the
    account *user_id*, with no other feature's hook run before it, and the
    messages flashed on the way, with the refusal as it is flashed."""
    with app.test_request_context("/admin/editions/new", method="POST", data=form):
        login_user(db.session.get(User, user_id))
        response = app.make_response(app.dispatch_request())
        flashed = get_flashed_messages(with_categories=True)
        return response, flashed, ("danger", gettext(REFUSED))


def _added(app):
    with app.app_context():
        db.session.remove()
        return Edition.query.filter_by(name="Edition C").first()


def _current(app, ids):
    with app.app_context():
        db.session.remove()
        current = EditionsService().current()
        names = {edition_id: key for key, edition_id in ids.items() if key != "staff"}
        return names.get(current.id) if current else None


def _form(year, published=True):
    form = {"name": "Edition C", "starts_on": f"{year}-11-01"}
    if published:
        form["published"] = "on"
    return form


# The editions stored, as (key, year, flagged), the new edition C, and
# whether an account that may not set the current edition is refused it.
CASES = [
    ("starting last", [("A", 2080, False), ("B", 2081, False)], _form(2099), True),
    ("the first one", [], _form(2099), True),
    (
        "starting last as a draft",
        [("A", 2080, False), ("B", 2081, False)],
        _form(2099, published=False),
        False,
    ),
    (
        "starting earlier",
        [("A", 2080, False), ("B", 2081, False)],
        _form(2079),
        False,
    ),
    (
        "starting last under a flag",
        [("A", 2080, True), ("B", 2081, False)],
        _form(2099),
        False,
    ),
]

PARAMS = [pytest.param(*case[1:], id=case[0]) for case in CASES]


@pytest.mark.parametrize("editions, form, refused", PARAMS)
def test_an_account_that_may_not_set_the_current_edition(
    test_client, editions, form, refused
):
    register_access_policy("editions.admin", _refuse_setting_the_current_edition)
    app = test_client.application
    ids = _setup(app, editions)
    before = _current(app, ids)

    response, flashed, reason = _post(app, ids["staff"], form)

    if refused:
        assert response.status_code == 400
        assert str(escape(reason[1])) in response.get_data(as_text=True)
        assert _added(app) is None
    else:
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/admin/editions")
        assert reason not in flashed
        assert _added(app) is not None
    assert _current(app, ids) == before


@pytest.mark.parametrize("editions, form, refused", PARAMS)
def test_an_account_that_sets_the_current_edition_adds_it(
    test_client, editions, form, refused
):
    app = test_client.application
    ids = _setup(app, editions)

    response, flashed, reason = _post(app, ids["staff"], form)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/editions")
    assert reason not in flashed
    assert _added(app) is not None
