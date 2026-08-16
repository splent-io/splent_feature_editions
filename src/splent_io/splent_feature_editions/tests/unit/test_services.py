"""
Unit tests for splent_feature_editions.

Pure logic only: slugs, the calendar helpers and the date-range copy.
Anything that needs the database lives in integration/functional.
"""

from datetime import date, timedelta
from types import SimpleNamespace

from splent_io.splent_feature_editions.services import EditionsService


def test_slugify_is_url_safe_and_never_empty():
    assert EditionsService.slugify("InnoSoft Days XIV") == "innosoft-days-xiv"
    assert EditionsService.slugify("  ¡Edición XIV!  ") == "edicion-xiv"
    assert EditionsService.slugify("") == "edition"


def test_is_over_uses_the_last_day():
    service = EditionsService.__new__(EditionsService)  # no repository needed
    today = date(2026, 8, 16)
    past = SimpleNamespace(starts_on=date(2025, 11, 3), ends_on=date(2025, 11, 6))
    ongoing = SimpleNamespace(starts_on=today - timedelta(days=1), ends_on=today)
    future = SimpleNamespace(starts_on=date(2026, 11, 3), ends_on=None)
    undated = SimpleNamespace(starts_on=None, ends_on=None)
    assert service.is_over(past, today) is True
    assert service.is_over(ongoing, today) is False
    assert service.is_over(future, today) is False
    assert service.is_over(undated, today) is False


def test_time_range_reads_naturally():
    from datetime import datetime

    from splent_io.splent_feature_editions.context import EditionsContext

    same_day = SimpleNamespace(
        starts_at=datetime(2025, 11, 4, 9, 30), ends_at=datetime(2025, 11, 4, 11, 0)
    )
    open_ended = SimpleNamespace(starts_at=datetime(2025, 11, 4, 8, 30), ends_at=None)
    undated = SimpleNamespace(starts_at=None, ends_at=None)
    assert EditionsContext.time_range(same_day) == "09:30 - 11:00"
    assert EditionsContext.time_range(open_ended) == "08:30"
    assert EditionsContext.time_range(undated) == ""
