"""The edition form locks what would change the current edition, and says why.

An account that may not set the current edition (has_role about
admin_set_current says no) also gets the Published box locked where
publishing or unpublishing the edition would change which edition is
current, with a hidden field that sends it as it is and a line that says
why. While no edition is flagged, the start dates decide which one is
current, and the form says so under the start date. The views are
dispatched without the hooks other features run before them and with no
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

# Edition A as the form edits it, edition B beside it (published, starting in
# 2081), whether the Published box of A is locked, and whether the form says
# that the start dates decide the current edition.
CASES = [
    ("the flagged edition", dict(is_current=True, year=2080), {}, True, False),
    (
        "a draft that is flagged",
        dict(is_current=True, published=False, year=2080),
        {},
        True,
        True,
    ),
    ("the one that starts last", dict(year=2082), {}, True, True),
    ("one that starts earlier", dict(year=2080), {}, False, True),
    ("a draft that would start last", dict(published=False, year=2082), {}, True, True),
    ("a draft that starts earlier", dict(published=False, year=2080), {}, False, True),
    ("one under another flag", dict(year=2082), dict(is_current=True), False, False),
    # The flagged edition is locked also when another edition carries the
    # flag too, as data written outside the form can leave it, although
    # unpublishing it would then move nothing.
    (
        "a flagged edition under a second flag",
        dict(is_current=True, year=2080),
        dict(is_current=True),
        True,
        False,
    ),
]


class _Form(HTMLParser):
    """The Published box, the hidden field that stands in for it, and the
    ids of the lines that explain a lock."""

    def __init__(self):
        super().__init__()
        self.checkbox = None
        self.hidden = None
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag != "input":
            return
        if attrs.get("id") == "published":
            self.checkbox = attrs
        elif attrs.get("type") == "hidden" and attrs.get("name") == "published":
            self.hidden = attrs


def _refuse_setting_the_current_edition(user, endpoint, view_args):
    return False if endpoint == "editions.admin_set_current" else None


def _editions(app, a, b):
    with app.app_context():
        ids = {}
        for key, values in (("A", a), ("B", {"year": 2081, **b})):
            values = dict(values)
            year = values.pop("year")
            edition = Edition(
                name=f"Edition {key}",
                slug=f"locked-edition-{key.lower()}",
                starts_on=date(year, 11, 1),
                ends_on=date(year, 11, 3),
                **{"published": True, "is_current": False, **values},
            )
            db.session.add(edition)
            db.session.commit()
            ids[key] = edition.id
        return ids


def _form(test_client, role, edition_id):
    """The edit form of *edition_id* as the view draws it for an account of
    *role*, with no other feature's hook run before it."""
    app = test_client.application
    with app.app_context():
        user_id = (
            UserRepository()
            .create(
                email=f"locked-{role}-editions@example.com",
                password="analytical",
                active=True,
                role=role,
            )
            .id
        )
    with app.test_request_context(f"/admin/editions/{edition_id}/edit"):
        login_user(db.session.get(User, user_id))
        response = app.make_response(app.dispatch_request())
    assert response.status_code == 200
    form = _Form()
    form.feed(response.get_data(as_text=True))
    assert form.checkbox is not None, "the form draws no Published box"
    return form


@pytest.mark.usefixtures("no_access_policies")
@pytest.mark.parametrize(
    "a, b, locked, dates", [c[1:] for c in CASES], ids=[c[0] for c in CASES]
)
def test_an_account_that_may_not_set_the_current_edition(
    test_client, a, b, locked, dates
):
    register_access_policy("editions.admin", _refuse_setting_the_current_edition)
    ids = _editions(test_client.application, a, b)
    form = _form(test_client, "staff", ids["A"])
    published = a.get("published", True)
    assert ("checked" in form.checkbox) is published
    if locked:
        assert "disabled" in form.checkbox
        assert "name" not in form.checkbox
        # The box is sent as it is, so saving the form keeps it.
        assert (form.hidden is not None) is published
        assert "published-locked" in form.ids
    else:
        assert "disabled" not in form.checkbox
        assert form.checkbox.get("name") == "published"
        assert form.hidden is None
        assert "published-locked" not in form.ids
    assert ("dates-decide-current" in form.ids) is dates


@pytest.mark.usefixtures("no_access_policies")
@pytest.mark.parametrize("role", ["staff", "admin"])
@pytest.mark.parametrize("a, b", [c[1:3] for c in CASES], ids=[c[0] for c in CASES])
def test_an_account_that_sets_the_current_edition_gets_no_lock(test_client, role, a, b):
    ids = _editions(test_client.application, a, b)
    form = _form(test_client, role, ids["A"])
    assert "disabled" not in form.checkbox
    assert form.checkbox.get("name") == "published"
    assert form.hidden is None
    assert not {"published-locked", "dates-decide-current"} & form.ids


class _Note(HTMLParser):
    """The text of the line that says the dates decide the current edition."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.text = ""

    def handle_starttag(self, tag, attrs):
        if self.depth:
            self.depth += 1
        elif dict(attrs).get("id") == "dates-decide-current":
            self.depth = 1

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.text += data


@pytest.mark.usefixtures("no_access_policies")
def test_the_dates_note_names_the_number_that_breaks_a_tie(test_client):
    """Of two published editions that start on the same day, the one with
    the higher number is current, and the note under the start date says so,
    in the language the page is drawn in."""
    from flask_babel import gettext

    register_access_policy("editions.admin", _refuse_setting_the_current_edition)
    app = test_client.application
    ids = _editions(app, dict(year=2080), {})
    with app.app_context():
        user_id = (
            UserRepository()
            .create(
                email="note-staff-editions@example.com",
                password="analytical",
                active=True,
                role="staff",
            )
            .id
        )
    with app.test_request_context(f"/admin/editions/{ids['A']}/edit"):
        login_user(db.session.get(User, user_id))
        response = app.make_response(app.dispatch_request())
        expected = gettext(
            "No published edition is flagged as current, so the site shows the "
            "published one that starts last, and of two that start on the same "
            "day the one with the higher number. Your account does not change "
            "which one that is."
        )
    note = _Note()
    note.feed(response.get_data(as_text=True))
    assert note.text.strip() == expected
