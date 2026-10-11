"""
Integration tests for splent_feature_editions.

Exercise the service against the real test database: the current edition
rule, the programme grouping, adopting events by date and the exclusive
current flag.
"""

from datetime import date, datetime

from splent_framework.db import db
from splent_io.splent_feature_editions.models import Edition
from splent_io.splent_feature_editions.services import EditionsService
from splent_io.splent_feature_events.models import Event


def _edition(name, start, end, **extra):
    edition = Edition(
        name=name,
        slug=EditionsService.slugify(name),
        starts_on=start,
        ends_on=end,
        **extra,
    )
    db.session.add(edition)
    db.session.commit()
    return edition


def test_current_prefers_the_flag_then_the_latest(test_client):
    with test_client.application.app_context():
        service = EditionsService()
        assert service.current() is None
        old = _edition("Old", date(2024, 11, 4), date(2024, 11, 6))
        new = _edition("New", date(2025, 11, 4), date(2025, 11, 6))
        assert service.current().id == new.id
        service.set_current(old)
        assert service.current().id == old.id
        assert Edition.query.get(new.id).is_current is False
        assert [e.id for e in service.past()] == [new.id]


def test_programme_groups_by_day_and_adopts_events_by_date(test_client):
    with test_client.application.app_context():
        service = EditionsService()
        edition = _edition("XIII", date(2025, 11, 3), date(2025, 11, 6))
        db.session.add_all(
            [
                Event(title="Tue", slug="tue", starts_at=datetime(2025, 11, 4, 9, 0)),
                Event(title="Thu", slug="thu", starts_at=datetime(2025, 11, 6, 9, 0)),
                Event(
                    title="Tue late",
                    slug="tue-late",
                    starts_at=datetime(2025, 11, 4, 16, 0),
                ),
                Event(
                    title="Elsewhere",
                    slug="elsewhere",
                    starts_at=datetime(2026, 1, 1, 9, 0),
                ),
                Event(title="Undated", slug="undated"),
            ]
        )
        db.session.commit()

        assert service.adopt_events(edition) == 3
        assert Event.query.filter_by(slug="elsewhere").first().edition_id is None
        assert Event.query.filter_by(slug="undated").first().edition_id is None

        # An undated event attached by hand closes the programme.
        undated = Event.query.filter_by(slug="undated").first()
        undated.edition_id = edition.id
        db.session.commit()

        programme = service.programme(edition)
        assert [d["date"] for d in programme] == [
            date(2025, 11, 4),
            date(2025, 11, 6),
            None,
        ]
        assert [e.slug for e in programme[0]["events"]] == ["tue", "tue-late"]
        assert service.event_count(edition) == 4
        assert service.countdown_target(edition) == ""  # already over


def test_removing_an_edition_keeps_its_events(test_client):
    with test_client.application.app_context():
        service = EditionsService()
        edition = _edition("XIV", date(2026, 11, 3), date(2026, 11, 5))
        db.session.add(
            Event(
                title="Keep me", slug="keep-me", starts_at=datetime(2026, 11, 3, 9, 0)
            )
        )
        db.session.commit()
        service.adopt_events(edition)
        service.remove(edition)
        kept = Event.query.filter_by(slug="keep-me").first()
        assert kept is not None and kept.edition_id is None


def test_edition_photos_attach_detach_and_order(test_client):
    from datetime import date

    from splent_io.splent_feature_editions.models import Edition
    from splent_io.splent_feature_editions.services import EditionsService
    from splent_io.splent_feature_media.models import MediaItem

    with test_client.application.app_context():
        svc = EditionsService()
        ed = Edition(
            name="Gallery Ed",
            slug="gallery-ed",
            starts_on=date(2085, 11, 1),
            ends_on=date(2085, 11, 2),
            published=True,
        )
        db.session.add(ed)
        db.session.commit()
        imgs = []
        for i in range(3):
            m = MediaItem(
                filename=f"g{i}.jpg",
                url=f"/static/uploads/g{i}.jpg",
                mime_type="image/jpeg",
                in_gallery=True,
            )
            db.session.add(m)
            imgs.append(m)
        db.session.commit()
        ids = [m.id for m in imgs]

        assert svc.attach_photos(ed, ids) == 3
        assert svc.attach_photos(ed, ids) == 0  # idempotent
        assert [p.media_id for p in svc.photos(ed)] == ids

        svc.reorder_photos(ed, [ids[2], ids[0], ids[1]])
        assert [p.media_id for p in svc.photos(ed)] == [ids[2], ids[0], ids[1]]

        svc.detach_photo(ed, ids[0])
        assert ids[0] not in svc.photo_media_ids(ed)
        assert len(svc.photos(ed)) == 2


def test_edition_sponsors_attach_detach(test_client):
    from datetime import date

    from splent_io.splent_feature_editions.models import Edition
    from splent_io.splent_feature_editions.services import EditionsService
    from splent_io.splent_feature_partners.models import Partner

    with test_client.application.app_context():
        svc = EditionsService()
        ed = Edition(
            name="Sponsor Ed",
            slug="sponsor-ed",
            starts_on=date(2084, 11, 1),
            ends_on=date(2084, 11, 2),
            published=True,
        )
        db.session.add(ed)
        db.session.commit()
        ps = [Partner(name=f"Corp {i}", active=(i == 0), order=i) for i in range(3)]
        db.session.add_all(ps)
        db.session.commit()
        ids = [p.id for p in ps]

        assert svc.attach_sponsors(ed, ids) == 3
        assert svc.attach_sponsors(ed, ids) == 0  # idempotent
        assert [s.partner_id for s in svc.sponsors(ed)] == ids
        svc.detach_sponsor(ed, ids[1])
        assert ids[1] not in svc.sponsor_partner_ids(ed)
        assert len(svc.sponsors(ed)) == 2
