"""The delete button asks for confirmation with the edition's name intact.

The name goes into the inline script of the button's form as JSON, so a
quote, a double quote or a closing script tag in it stays part of the text
the browser shows and cannot end the string and run the rest as code.
"""

import json
import re
from html.parser import HTMLParser

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_editions.models import Edition

NAME = """Ada's "first" days </script><script>alert(1)</script>"""


class _Confirmations(HTMLParser):
    """The onsubmit script of each form, by where the form leads, as the
    browser reads it once the attribute is unescaped."""

    def __init__(self):
        super().__init__()
        self.scripts = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form" and attrs.get("onsubmit"):
            self.scripts[attrs.get("action")] = attrs["onsubmit"]


def test_a_quote_in_the_name_does_not_break_the_confirmation(test_client):
    app = test_client.application
    with app.app_context():
        admin = UserRepository().create(
            email="confirm-admin-editions@example.com",
            password="analytical",
            active=True,
            role="admin",
        )
        edition = Edition(name=NAME, slug="a-quoted-edition")
        db.session.add(edition)
        db.session.commit()
        admin_id, edition_id = admin.id, edition.id
    with test_client.session_transaction() as session:
        session["_user_id"] = str(admin_id)
        session["_fresh"] = True
    response = test_client.get("/admin/editions")
    assert response.status_code == 200
    page = _Confirmations()
    page.feed(response.get_data(as_text=True))
    script = page.scripts[f"/admin/editions/{edition_id}/delete"]
    match = re.fullmatch(r"return confirm\((.*)\)", script)
    assert match, script
    # One string literal, which holds the whole name and nothing else.
    assert json.loads(match.group(1)) == f"Remove {NAME}? Its events are kept."
