# splent_feature_editions

The `editions` feature of a [SPLENT](https://splent.io) product line.

A SPLENT feature is a Python package that a product composes with others.
Its models, routes, services, templates and hooks are registered when the
product starts. What this feature provides and requires is listed in the
`[tool.splent.contract]` section of `pyproject.toml`, which
`splent feature:contract --write` keeps in sync with the source.

## What it does

The editions of a recurring event. It refines `splent_feature_events`, so
every event can belong to an edition. `/editions` is the archive, with the
current edition on top, and `/editions/<slug>` shows one edition with its
programme day by day, its photos, posters and sponsors. With a current
edition, `/events` becomes that edition's programme and the home page hero
shows its dates, venue and registration link. All of it goes through the
slots events opens, so this feature copies none of its templates.

The panel manages the editions at `/admin/editions`. There an edition is
created, edited, flagged as the current one or deleted, gets its photo
gallery, posters and sponsors, and adopts the events with no edition dated
within it.

The events form gets an edition selector, which offers "No edition" and
every edition. Before it is drawn, this feature sends the
`event-edition-choices` signal with the account, the choices and the event,
so another feature may narrow what the selector offers that account without
this one knowing about it. A listener returns the choices it allows, or None
to have no say, and the selector keeps what every listener allows. The
edition the event is in already always stays, so the form never moves an
event by leaving its edition out. `splent_feature_edition_staff` listens
there.

## Access

The screens of this feature under `/admin/editions` open for the accounts
whose role is `admin` or `staff`, the same pair the admin dashboard lets in.
Any other signed-in account gets 403 and does not see the Editions link in
the sidebar, and an anonymous visitor is sent to log in. The public pages
stay open to everyone. The `/admin/editions/<id>/staff` screens belong to
`splent_feature_edition_staff` and follow its rules.

Another feature can decide for these screens through an access policy, which
the framework asks before the roles (`register_access_policy` for the
endpoints under `editions.admin`). `splent_feature_edition_staff` registers
one, which lets in an account that holds a role in some edition although its
own role is `user`, and that feature then narrows it to what its role allows
in each edition. `splent_feature_edition_staff` also keeps out a `staff`
account that holds no role in an edition. The sidebar link follows the same
answer. Without such a feature the roles alone decide, and to let a person
manage the editions you give their account the staff role.

```bash
splent feature:auth set-role someone@example.com staff
```

With `splent_feature_edition_staff` installed, give the person a role in an
edition instead (see that feature). There, taking events out of the site
level, where an event with no edition sits, or into it belongs to the site
administrator, with adopting events as the one deliberate exception. The
editor of an edition may adopt the events with no edition dated within it,
and from then on they are the edition's events and its staff manage them.
That is how an editor brings site-level events into their edition.

The edit form of an edition offers the current edition flag to the accounts
that the screen setting the current edition lets in. It asks `has_role`
about `editions.admin_set_current`, so an access policy for that screen
decides here too. Anyone else sees the flag without being able to change
it, and saving the form keeps the flag as it is.

## Use it in a product

```bash
splent feature:add splent_feature_editions
```

## Develop

```bash
splent feature:test splent_feature_editions
splent feature:contract splent_feature_editions
```

## Release

```bash
splent feature:release splent_feature_editions --dry-run --bump patch
splent feature:release splent_feature_editions
```

The first command rehearses the release and changes nothing. The second
publishes it to the git forge and to PyPI, and a PyPI version is permanent.
