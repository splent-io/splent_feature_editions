"""Seeder for splent_feature_editions.

Ships no content on purpose. Which editions a site has had is the product's
story, so each product declares them in its own seeders.py (with
``replaces = ("splent_io.splent_feature_editions",)``), typically creating the
past editions, flagging the next one as current and calling
``EditionsService.adopt_events`` so an already seeded programme falls into
place. See innosoft_app for the reference implementation.
"""

from splent_framework.seeders.BaseSeeder import BaseSeeder


class EditionsSeeder(BaseSeeder):
    def run(self):
        return None
