"""Signals of splent_feature_editions.

``event-edition-choices`` is sent when the events form draws its edition
selector, so another feature can narrow what it offers without this feature
knowing about it. The listener gets the account (``user``), what the
selector would offer (``choices``, every edition, with None standing for "No
edition") and the event being edited (``event``, None for a new one). It
returns the choices it allows, as editions or their ids, or None to have no
say. The selector keeps what every listener that has a say allows, and with
no listener it offers every edition and "No edition". The edition the event
is in already always stays, since keeping the event there moves nothing.

A feature that narrows the events admin per edition connects here, so the
form offers no destination its gate would refuse::

    from splent_framework.signals.signal_utils import connect_signal

    @connect_signal("event-edition-choices", "splent_feature_edition_staff")
    def offer_my_editions(sender, user=None, choices=(), event=None, **kwargs):
        return [c for c in choices if c is not None and ...]
"""

from splent_framework.signals.signal_utils import define_signal

event_edition_choices = define_signal(
    "event-edition-choices", "splent_feature_editions"
)
