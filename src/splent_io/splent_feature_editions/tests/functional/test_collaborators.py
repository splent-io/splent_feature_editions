"""An edition lists its collaborators apart from its sponsors."""

import pytest

from splent_framework.db import db
from splent_io.splent_feature_editions.models import Edition, EditionSponsor
from splent_io.splent_feature_partners.models import Partner

pytestmark = pytest.mark.skipif(
    not hasattr(Partner, "kind"), reason="partners 0.10.0 brought the kinds"
)


def _page(client, **kinds):
    with client.application.app_context():
        edition = Edition(name="Days", slug="days")
        db.session.add(edition)
        db.session.flush()
        for order, (name, kind) in enumerate(kinds.items()):
            partner = Partner(name=name, kind=kind)
            db.session.add(partner)
            db.session.flush()
            db.session.add(
                EditionSponsor(
                    edition_id=edition.id, partner_id=partner.id, order=order
                )
            )
        db.session.commit()
    response = client.get("/editions/days")
    if response.status_code == 302:
        pytest.skip("the product under test keeps public pages behind a login")
    return response.get_data(as_text=True)


def test_each_under_its_heading(test_client):
    html = _page(test_client, Club="collaborator", Bank="sponsor", Uni="partner")

    sponsors = html[
        html.index('id="patrocinadores"') : html.index('id="colaboradores"')
    ]
    collaborators = html[html.index('id="colaboradores"') :]
    assert "Bank" in sponsors and "Uni" in sponsors and "Club" not in sponsors
    assert "Club" in collaborators


def test_without_collaborators_there_is_one_heading(test_client):
    html = _page(test_client, Bank="sponsor")

    assert 'id="patrocinadores"' in html
    assert 'id="colaboradores"' not in html
