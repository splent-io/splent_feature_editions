"""The edition selector of the events form, and who narrows it.

The selector offers "No edition" and every edition, and sends
``event-edition-choices`` so that another feature may narrow that for the
account, without this feature knowing who listens. Each test runs with none
of the listeners other features connected, as in a product without them, and
connects its own where it needs one.
"""

from datetime import date
from html.parser import HTMLParser
from types import SimpleNamespace

import pytest
from flask_login import login_user

from splent_framework.db import db
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_editions.models import Edition
from splent_io.splent_feature_editions.services import EditionsService
from splent_io.splent_feature_editions.signals import event_edition_choices

NOBODY = SimpleNamespace(id=None, is_authenticated=False)


@pytest.fixture
def no_listeners():
    """The selector's signal with no listener, put back as it was after."""
    connected = list(event_edition_choices.receivers_for(None))
    for receiver in connected:
        event_edition_choices.disconnect(receiver)
    try:
        yield
    finally:
        for receiver in connected:
            event_edition_choices.connect(receiver)


def _editions(app):
    """Editions A and B, by key."""
    with app.app_context():
        ids = {}
        for key, year in (("A", 2083), ("B", 2084)):
            edition = Edition(
                name=f"Edition {key}",
                slug=f"choices-edition-{key.lower()}",
                starts_on=date(year, 11, 1),
                ends_on=date(year, 11, 3),
            )
            db.session.add(edition)
            db.session.commit()
            ids[key] = edition.id
        return ids


def _choices(app, ids, event=None):
    """What the selector offers, as keys of *ids*, None for "No edition"."""
    names = {edition_id: key for key, edition_id in ids.items()}
    with app.test_request_context():
        offered = EditionsService().event_choices(NOBODY, event)
        return {names[c.id] if c is not None else None for c in offered}


def _only(*keys, ids):
    allowed = [ids[key] if key else None for key in keys]

    def listener(sender, choices=(), **kwargs):
        return [c for c in choices if (c.id if c is not None else None) in allowed]

    return listener


@pytest.mark.usefixtures("no_listeners")
def test_with_no_listener_the_selector_offers_every_edition(test_client):
    app = test_client.application
    ids = _editions(app)
    assert _choices(app, ids) == {None, "A", "B"}


@pytest.mark.usefixtures("no_listeners")
def test_a_listener_narrows_the_selector(test_client):
    app = test_client.application
    ids = _editions(app)
    with event_edition_choices.connected_to(_only("B", ids=ids)):
        assert _choices(app, ids) == {"B"}


@pytest.mark.usefixtures("no_listeners")
def test_a_listener_may_answer_with_ids_or_have_no_say(test_client):
    app = test_client.application
    ids = _editions(app)

    def by_id(sender, **kwargs):
        return [None, ids["A"]]

    def no_say(sender, **kwargs):
        return None

    with event_edition_choices.connected_to(by_id):
        with event_edition_choices.connected_to(no_say):
            assert _choices(app, ids) == {None, "A"}


@pytest.mark.usefixtures("no_listeners")
def test_the_selector_keeps_what_every_listener_allows(test_client):
    app = test_client.application
    ids = _editions(app)
    with event_edition_choices.connected_to(_only(None, "A", ids=ids)):
        with event_edition_choices.connected_to(_only("A", "B", ids=ids)):
            assert _choices(app, ids) == {"A"}


@pytest.mark.usefixtures("no_listeners")
@pytest.mark.parametrize("edition", ["A", None])
def test_the_edition_the_event_is_in_always_stays(test_client, edition):
    app = test_client.application
    ids = _editions(app)
    event = SimpleNamespace(edition_id=ids[edition] if edition else None)
    with event_edition_choices.connected_to(_only("B", ids=ids)):
        assert _choices(app, ids, event) == {edition, "B"}


class _Options(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = []

    def handle_starttag(self, tag, attrs):
        if tag == "option":
            self.values.append(dict(attrs).get("value"))


@pytest.mark.usefixtures("no_listeners")
@pytest.mark.parametrize("listener", [False, True])
def test_the_events_form_draws_what_the_selector_offers(test_client, listener):
    from splent_io.splent_feature_editions.hooks import event_edition_field

    app = test_client.application
    ids = _editions(app)
    with app.app_context():
        user = UserRepository().create(
            email="choices-editions@example.com",
            password="analytical",
            active=True,
            role="staff",
        )
        user_id = user.id
    expected = {"", str(ids["A"]), str(ids["B"])}
    with app.test_request_context():
        login_user(db.session.get(User, user_id))
        if listener:
            with event_edition_choices.connected_to(_only("A", ids=ids)):
                html = event_edition_field(None)
            expected = {str(ids["A"])}
        else:
            html = event_edition_field(None)
    options = _Options()
    options.feed(str(html))
    assert set(options.values) == expected
    assert len(options.values) == len(expected)


def _raises(sender, **kwargs):
    raise RuntimeError("the listener broke")


@pytest.mark.usefixtures("no_listeners")
@pytest.mark.parametrize("role", ["staff", "admin"])
@pytest.mark.parametrize("edition", [None, "A"])
def test_a_listener_that_raises_is_logged_and_narrows_nothing(
    test_client, caplog, role, edition
):
    """The selector offers what it offers with no listener, so the site
    administrator keeps every choice and the event its own edition."""
    from splent_io.splent_feature_editions.hooks import event_edition_field

    app = test_client.application
    ids = _editions(app)
    with app.app_context():
        user_id = (
            UserRepository()
            .create(
                email=f"raises-{role}-editions@example.com",
                password="analytical",
                active=True,
                role=role,
            )
            .id
        )
    event = SimpleNamespace(edition_id=ids[edition] if edition else None)
    with app.test_request_context():
        login_user(db.session.get(User, user_id))
        with event_edition_choices.connected_to(_raises):
            html = event_edition_field(event)
    options = _Options()
    options.feed(str(html))
    assert options.values == ["", str(ids["B"]), str(ids["A"])]
    failures = [r for r in caplog.records if r.exc_info and r.levelname == "ERROR"]
    assert len(failures) == 1
    assert "the listener broke" in str(failures[0].exc_info[1])
