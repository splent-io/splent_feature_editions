"""What the current edition would be after a save, with nothing saved.

EditionsService.current_if_saved answers with the query current() runs, on
the values the save would write, and leaves the database and the session as
they were. Against the real test database, since the answer comes from it.
"""

from datetime import date

import pytest

from splent_framework.db import db
from splent_io.splent_feature_editions.models import Edition
from splent_io.splent_feature_editions.services import EditionsService


def _edition(key, year, **extra):
    edition = Edition(
        name=f"Edition {key}",
        slug=f"if-saved-edition-{key.lower()}",
        starts_on=date(year, 11, 1),
        ends_on=date(year, 11, 3),
        **{"published": True, **extra},
    )
    db.session.add(edition)
    db.session.commit()
    return edition


def _stored(edition_id):
    """The edition as the database holds it, read on a fresh session."""
    db.session.remove()
    edition = db.session.get(Edition, edition_id)
    return {
        "is_current": edition.is_current,
        "published": edition.published,
        "starts_on": edition.starts_on,
        "number": edition.number,
    }


# The change asked about edition A, the edition flagged as current, the year
# A starts in (B starts in 2081), and which edition current() returns before
# and after the change.
CASES = [
    ("unpublishing the flagged edition", "A", 2080, {"published": False}, "A", "B"),
    ("unpublishing under another flag", "B", 2082, {"published": False}, "B", "B"),
    (
        "moving the flagged edition",
        "A",
        2080,
        {"starts_on": date(2001, 1, 1)},
        "A",
        "A",
    ),
    (
        "unpublishing the one that starts last",
        None,
        2082,
        {"published": False},
        "A",
        "B",
    ),
    (
        "unpublishing one that starts earlier",
        None,
        2080,
        {"published": False},
        "B",
        "B",
    ),
    (
        "moving past the one that starts last",
        None,
        2080,
        {"starts_on": date(2099, 1, 1)},
        "B",
        "A",
    ),
    (
        "moving behind the one that starts last",
        None,
        2082,
        {"starts_on": date(2001, 1, 1)},
        "A",
        "B",
    ),
    (
        "moving and staying earlier",
        None,
        2080,
        {"starts_on": date(2001, 1, 1)},
        "B",
        "B",
    ),
    ("flagging the edition", "B", 2080, {"is_current": True}, "B", "A"),
]


@pytest.mark.parametrize(
    "flag, year, change, before, after",
    [c[1:] for c in CASES],
    ids=[c[0] for c in CASES],
)
def test_the_answer_follows_current(test_client, flag, year, change, before, after):
    with test_client.application.app_context():
        service = EditionsService()
        ids = {
            "A": _edition("A", year, is_current=flag == "A").id,
            "B": _edition("B", 2081, is_current=flag == "B").id,
        }
        names = {edition_id: key for key, edition_id in ids.items()}
        stored = _stored(ids["A"])
        a = db.session.get(Edition, ids["A"])
        assert names[service.current().id] == before
        assert names[service.current_if_saved(a, change).id] == after
        # Nothing was saved, and current() answers as it did.
        assert names[service.current().id] == before
        assert _stored(ids["A"]) == stored


def test_the_number_breaks_a_tie_of_start_dates(test_client):
    with test_client.application.app_context():
        service = EditionsService()
        a = _edition("A", 2080, number=1)
        b = _edition("B", 2080, number=2)
        a_id, b_id = a.id, b.id
        assert service.current().id == b_id
        assert service.current_if_saved(a, {"number": 3}).id == a_id
        assert service.current().id == b_id


@pytest.mark.parametrize("change", [{}, {"name": "Renamed"}], ids=["as is", "renamed"])
def test_saving_one_of_two_flagged_editions(test_client, change):
    """Data written outside the form can leave two editions flagged, and
    current() returns the one stored last. Saving the other clears that
    flag, as save() keeps the flag exclusive, so the answer is the edition
    saved, with nothing it reads changed."""
    with test_client.application.app_context():
        service = EditionsService()
        a_id = _edition("A", 2080, is_current=True).id
        b_id = _edition("B", 2081, is_current=True).id
        db.session.remove()
        a = db.session.get(Edition, a_id)
        assert service.current().id == b_id
        assert service.current_if_saved(a, change).id == a_id
        assert service.current().id == b_id
        assert _stored(b_id)["is_current"] is True
        # The save itself does what the answer said.
        service.save(db.session.get(Edition, a_id), change)
        assert service.current().id == a_id


def test_publishing_a_draft_that_starts_last(test_client):
    with test_client.application.app_context():
        service = EditionsService()
        a = _edition("A", 2082, published=False)
        b = _edition("B", 2081)
        a_id, b_id = a.id, b.id
        assert service.current().id == b_id
        assert service.current_if_saved(a, {"published": True}).id == a_id
        assert service.current().id == b_id
        assert _stored(a_id)["published"] is False


def test_nothing_read_inside_the_savepoint_outlives_it(test_client):
    """Flagging B clears the flag of A inside the savepoint, and current(),
    with B a draft, reads A there. The session reads A again afterwards, so
    the edition handed back does not keep the flag the savepoint cleared."""
    with test_client.application.app_context():
        service = EditionsService()
        a_id = _edition("A", 2080, is_current=True).id
        b_id = _edition("B", 2081, published=False).id
        db.session.remove()
        b = db.session.get(Edition, b_id)
        current = service.current_if_saved(b, {"is_current": True})
        assert current.id == a_id
        assert current.is_current is True
        assert db.session.get(Edition, b_id).is_current is False
        assert _stored(a_id)["is_current"] is True


def test_a_later_commit_saves_none_of_it(test_client):
    with test_client.application.app_context():
        service = EditionsService()
        a = _edition("A", 2080)
        a_id = a.id
        service.current_if_saved(a, {"published": False, "number": 7})
        assert not db.session.dirty
        db.session.commit()
        assert _stored(a_id)["published"] is True
        assert _stored(a_id)["number"] is None


def test_values_current_does_not_read_are_not_written(test_client):
    """A slug the view would make unique first is never flushed, so it
    cannot break the unique index on the way to the answer."""
    with test_client.application.app_context():
        service = EditionsService()
        a = _edition("A", 2080)
        b = _edition("B", 2081)
        b_id = b.id
        current = service.current_if_saved(
            a, {"slug": b.slug, "name": "Renamed", "published": True}
        )
        assert current.id == b_id
