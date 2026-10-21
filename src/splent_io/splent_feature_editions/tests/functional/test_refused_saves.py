"""A save that says which edition is current is refused to who may not say it.

The edition form locks the current edition flag, and the Published box
where it decides the current edition, for an account that has_role refuses
admin_set_current. A crafted or a stale form can still send them, so the
view itself answers 403 and saves nothing for such an account when the
form sends a flag other than the edition's own, or when current() would
return another edition after the save. A panel account that may set the
current edition saves all of it. The views are dispatched without the hooks
other features run before them, with a policy of the test's own or none, so
these tests check this feature whatever policy decides.
"""

from datetime import date

import pytest
from flask_login import login_user
from werkzeug.exceptions import Forbidden

from splent_framework.db import db
from splent_framework.decorators.decorators import register_access_policy
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_editions.models import Edition
from splent_io.splent_feature_editions.services import EditionsService

# Edition A as stored, edition B beside it (published, starting on 1 November
# 2081, unless it says otherwise, and stored after A), what the form changes
# in A, and what an account that may not set the current edition gets back.
SAVES = [
    ("flagging the edition", dict(year=2080), {}, {"is_current": True}, 403),
    (
        "unflagging the flagged edition",
        dict(year=2080, is_current=True),
        {},
        {"is_current": False},
        403,
    ),
    (
        "unpublishing the one that starts last",
        dict(year=2082),
        {},
        {"published": False},
        403,
    ),
    (
        "unpublishing one that starts earlier",
        dict(year=2080),
        {},
        {"published": False},
        302,
    ),
    (
        "moving past the one that starts last",
        dict(year=2080),
        {},
        {"starts_on": date(2099, 1, 1)},
        403,
    ),
    ("renaming", dict(year=2080), {}, {"name": "Renamed"}, 302),
    (
        "renaming the flagged edition",
        dict(year=2080, is_current=True),
        {},
        {"name": "Renamed"},
        302,
    ),
    (
        # Data written outside the form can leave two editions flagged, and
        # the one stored last is current. Saving the other clears its flag.
        "renaming one of two flagged editions",
        dict(year=2080, is_current=True),
        dict(is_current=True),
        {"name": "Renamed"},
        403,
    ),
]

CASES = [pytest.param(*save[1:], id=save[0]) for save in SAVES]


def _refuse_setting_the_current_edition(user, endpoint, view_args):
    return False if endpoint == "editions.admin_set_current" else None


def _setup(app, a, b):
    """Editions A and B as asked, and a panel account with the staff role."""
    with app.app_context():
        ids = {}
        for key, values in (("A", a), ("B", {"year": 2081, **b})):
            values = dict(values)
            year = values.pop("year")
            edition = Edition(
                name=f"Edition {key}",
                slug=f"refused-edition-{key.lower()}",
                starts_on=date(year, 11, 1),
                ends_on=date(year, 11, 3),
                **{"published": True, "is_current": False, **values},
            )
            db.session.add(edition)
            db.session.commit()
            ids[key] = edition.id
        ids["staff"] = (
            UserRepository()
            .create(
                email="refused-staff-editions@example.com",
                password="analytical",
                active=True,
                role="staff",
            )
            .id
        )
        return ids


def _state(app, ids):
    """Edition A as stored, and which edition is current, by key."""
    with app.app_context():
        db.session.remove()
        edition = db.session.get(Edition, ids["A"])
        current = EditionsService().current()
        names = {ids["A"]: "A", ids["B"]: "B"}
        return {
            "name": edition.name,
            "published": edition.published,
            "starts_on": edition.starts_on,
            "is_current": edition.is_current,
            "current": names.get(current.id) if current else None,
        }


def _form(state, change):
    """What the edit form sends for edition A as stored, with *change*."""
    values = {**state, **change}
    form = {"name": values["name"], "starts_on": values["starts_on"].isoformat()}
    if values["published"]:
        form["published"] = "on"
    if values["is_current"]:
        form["is_current"] = "on"
    return form


def _post(app, user_id, url, form):
    """The status the view answers a POST of *form* to *url* with, for the
    account *user_id*, with no other feature's hook run before it."""
    with app.test_request_context(url, method="POST", data=form):
        login_user(db.session.get(User, user_id))
        try:
            return app.make_response(app.dispatch_request()).status_code
        except Forbidden:
            return 403


@pytest.mark.usefixtures("no_access_policies")
@pytest.mark.parametrize("a, b, change, expected", CASES)
def test_an_account_that_may_not_set_the_current_edition(
    test_client, a, b, change, expected
):
    register_access_policy("editions.admin", _refuse_setting_the_current_edition)
    app = test_client.application
    ids = _setup(app, a, b)
    before = _state(app, ids)
    status = _post(
        app, ids["staff"], f"/admin/editions/{ids['A']}/edit", _form(before, change)
    )
    assert status == expected
    after = _state(app, ids)
    if expected == 403:
        # Nothing of the form was applied on the way to the 403.
        assert after == before
    else:
        assert after == {**before, **change}


@pytest.mark.usefixtures("no_access_policies")
@pytest.mark.parametrize("a, b, change, expected", CASES)
def test_an_account_that_sets_the_current_edition_saves_it(
    test_client, a, b, change, expected
):
    app = test_client.application
    ids = _setup(app, a, b)
    before = _state(app, ids)
    status = _post(
        app, ids["staff"], f"/admin/editions/{ids['A']}/edit", _form(before, change)
    )
    assert status == 302
    after = _state(app, ids)
    assert {key: after[key] for key in change} == change


@pytest.mark.usefixtures("no_access_policies")
@pytest.mark.parametrize("refused", [True, False])
@pytest.mark.parametrize("flagged", [True, False])
def test_a_new_edition_is_flagged_by_who_may_set_the_current_edition(
    test_client, refused, flagged
):
    if refused:
        register_access_policy("editions.admin", _refuse_setting_the_current_edition)
    app = test_client.application
    ids = _setup(app, dict(year=2080), {})
    form = {"name": "Edition C", "starts_on": "2079-11-01", "published": "on"}
    if flagged:
        form["is_current"] = "on"
    status = _post(app, ids["staff"], "/admin/editions/new", form)
    with app.app_context():
        db.session.remove()
        added = Edition.query.filter_by(name="Edition C").first()
    if refused and flagged:
        assert status == 403
        assert added is None
    else:
        assert status == 302
        assert added is not None
        assert added.is_current is flagged
