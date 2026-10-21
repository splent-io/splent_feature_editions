"""Whether a new edition would move the current edition, with nothing saved.

EditionsService.current_moves_if_added writes the new edition inside a
savepoint, asks current() before and inside it, and rolls the savepoint
back, so the answer comes from the query current() runs and the database
and the session are left as they were. Against the real test database,
since the answer comes from it.
"""

from datetime import date

import pytest

from splent_framework.db import db
from splent_io.splent_feature_editions.models import Edition
from splent_io.splent_feature_editions.services import EditionsService


def _edition(key, year, **extra):
    edition = Edition(
        name=f"Edition {key}",
        slug=f"if-added-edition-{key.lower()}",
        starts_on=date(year, 11, 1),
        ends_on=date(year, 11, 3),
        **{"published": True, **extra},
    )
    db.session.add(edition)
    db.session.commit()
    return edition


def _new(year, **extra):
    """What the new edition form sends, as edition_form_data reads it."""
    return {
        "name": "Edition C",
        "slug": "",
        "number": None,
        "starts_on": date(year, 11, 1),
        "ends_on": date(year, 11, 3),
        "is_current": False,
        "published": True,
        **extra,
    }


# Edition A as stored (B is published and starts in 2081), the new edition,
# and whether current() would return another edition with it saved.
CASES = [
    ("a published one that starts last", {}, _new(2099), True),
    ("a published one that starts earlier", {}, _new(2079), False),
    ("a draft that starts last", {}, _new(2099, published=False), False),
    ("a published one under a flag", {"is_current": True}, _new(2099), False),
    (
        "a flagged one",
        {"is_current": True},
        _new(2079, is_current=True),
        True,
    ),
    (
        # The flag clears the one of A, so the latest published one is
        # current again, B, although the new edition is a draft.
        "a flagged draft",
        {"is_current": True},
        _new(2079, is_current=True, published=False),
        True,
    ),
    (
        "one that ties on the start date with a higher number",
        {},
        _new(2081, number=9),
        True,
    ),
]


@pytest.mark.parametrize(
    "a, new, moves", [c[1:] for c in CASES], ids=[c[0] for c in CASES]
)
def test_the_answer_follows_current(test_client, a, new, moves):
    with test_client.application.app_context():
        service = EditionsService()
        _edition("A", 2080, **a)
        _edition("B", 2081, number=1)
        before = service.current().id
        assert service.current_moves_if_added(new) is moves
        # Nothing was saved, and current() answers as it did.
        db.session.remove()
        assert service.current().id == before
        assert Edition.query.count() == 2
        assert Edition.query.filter_by(is_current=True).count() == int(
            bool(a.get("is_current"))
        )


def test_the_first_published_edition_moves_it(test_client):
    """With no edition published, nothing is current, and a new published
    one would be."""
    with test_client.application.app_context():
        service = EditionsService()
        assert service.current() is None
        assert service.current_moves_if_added(_new(2079)) is True
        assert Edition.query.count() == 0


def test_a_later_commit_saves_none_of_it(test_client):
    with test_client.application.app_context():
        service = EditionsService()
        _edition("A", 2080)
        service.current_moves_if_added(_new(2099))
        assert not db.session.new
        db.session.commit()
        db.session.remove()
        assert [e.name for e in Edition.query.all()] == ["Edition A"]


def test_a_new_edition_with_a_taken_slug_is_still_answered(test_client):
    """The view makes the slug unique only when it saves, so the answer
    must not depend on it."""
    with test_client.application.app_context():
        service = EditionsService()
        _edition("A", 2080)
        new = _new(2099, slug="if-added-edition-a", name="Edition A")
        assert service.current_moves_if_added(new) is True
        db.session.remove()
        assert Edition.query.count() == 1
