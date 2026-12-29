from datetime import date

from flask import abort, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_babel import ngettext

from splent_io.splent_feature_editions import editions_bp
from splent_io.splent_feature_editions.models import Edition
from splent_framework.decorators.decorators import has_role, role_required
from splent_framework.rich_text import is_safe_url
from splent_framework.roles import PANEL_ROLES
from splent_framework.services.service_locator import service_proxy
from splent_framework.utils.form_helpers import form_int


editions_service = service_proxy("EditionsService")
media_service = service_proxy("MediaService")
partners_service = service_proxy("PartnersService")


# =====================================================================
# PUBLIC
# =====================================================================
@editions_bp.route("/editions", methods=["GET"])
def index():
    """The archive: the current edition on top, then every past one."""
    current = editions_service.current()
    return render_template(
        "editions/index.html",
        current=current,
        past=editions_service.past(current),
    )


@editions_bp.route("/editions/<slug>", methods=["GET"])
def detail(slug):
    edition = editions_service.get_by_slug(slug)
    if edition is None or not edition.published:
        abort(404)
    return render_template(
        "editions/detail.html",
        edition=edition,
        programme=editions_service.programme(edition),
        is_current=edition is editions_service.current(),
    )


# =====================================================================
# ADMIN — the "plugin" screen, same pattern as events
# =====================================================================
def _parse_date(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def edition_form_data(form):
    """The values the edit form of an edition sends, as save() takes them.

    Public so that a feature which checks a save before the view runs, from
    a before_request hook, reads the form exactly as the view saves it.
    """
    number = (form.get("number") or "").strip()
    return {
        "name": (form.get("name") or "").strip(),
        "slug": (form.get("slug") or "").strip(),
        "number": int(number) if number.isdigit() else None,
        "starts_on": _parse_date(form.get("starts_on")),
        "ends_on": _parse_date(form.get("ends_on")),
        "venue": (form.get("venue") or "").strip(),
        "summary": (form.get("summary") or "").strip(),
        "description": (form.get("description") or "").strip(),
        "image": (form.get("image") or "").strip(),
        "registration_url": (form.get("registration_url") or "").strip(),
        "is_current": bool(form.get("is_current")),
        "published": bool(form.get("published")),
        "order": form_int(form, "order"),
    }


def _may(endpoint, edition=None):
    """Whether the account may open *endpoint*, for *edition* when given.

    Asked as role_required asks it, with the endpoint, so an access policy
    another feature registers for that screen answers here too, and a
    button or a control is offered to exactly the accounts the screen lets
    in.
    """
    return has_role(
        *PANEL_ROLES,
        endpoint=endpoint,
        view_args={"edition_id": edition.id} if edition is not None else None,
    )


def _may_flag_current(edition=None):
    """Whether the account may say which edition is current, asked as for
    admin_set_current, the screen that does only that."""
    return _may("editions.admin_set_current", edition)


def _published_decides_current(edition):
    """Whether publishing or unpublishing *edition* changes which edition
    is current. The flagged edition is the current one whenever it is
    published, so for it the answer is always yes. For any other, the
    service works out what current() would return after the change."""
    if edition.is_current:
        return True
    before = editions_service.current()
    before_id = before.id if before is not None else None
    after = editions_service.current_if_saved(
        edition, {"published": not edition.published}
    )
    return (after.id if after is not None else None) != before_id


def _id(edition):
    return edition.id if edition is not None else None


def _moves_the_current_edition(edition, data):
    """Whether saving *data*, the edit form's values, into *edition* says
    which edition is current: a flag other than the edition's own, or any
    other change after which current() returns another edition, which the
    service works out without saving anything."""
    if data["is_current"] != bool(edition.is_current):
        return True
    before = _id(editions_service.current())
    return _id(editions_service.current_if_saved(edition, data)) != before


def _dates_decide_current():
    """Whether the start dates decide which edition is current, as they do
    while no published edition is flagged and current() falls back to the
    latest published one."""
    current = editions_service.current()
    return current is None or not current.is_current


def _address_errors(data):
    """Why the addresses among *data*, the form's values, cannot be stored.

    The image goes into the src of an img on the edition page and its card,
    and the registration page into the href of the Register button there
    and on the homepage, so each must be an address is_safe_url accepts:
    http, https, mailto or a path on this site. A javascript: or data:
    address would run in the browser of whoever opens the page or clicks
    the button.
    """
    errors = []
    if not is_safe_url(data.get("image")):
        errors.append(
            _(
                "The image address must start with http:// or https://, or be a "
                "path on this site."
            )
        )
    if not is_safe_url(data.get("registration_url")):
        errors.append(
            _(
                "The registration address must start with http://, https:// or "
                "mailto:, or be a path on this site."
            )
        )
    return errors


def _form(edition, typed=None):
    """The form adding an edition, or editing *edition* when given, filled
    from *typed*, what a refused save sent, when given, and otherwise from
    what is stored. The controls that say which edition is current are
    locked for an account that may not say it, as stored."""
    if edition is None:
        return render_template(
            "editions/admin/form.html",
            edition=None,
            may_flag_current=_may_flag_current(),
            typed=typed,
        )
    # An account that may not say which edition is current gets the
    # controls that would say it locked, and is told why.
    may_flag = _may_flag_current(edition)
    return render_template(
        "editions/admin/form.html",
        edition=edition,
        may_flag_current=may_flag,
        lock_published=not may_flag and _published_decides_current(edition),
        dates_decide_current=not may_flag and _dates_decide_current(),
        typed=typed,
    )


def _refused(edition, errors):
    """The form again, for a save that changed nothing: *errors* flashed
    above it and what was typed still in it, so nothing has to be typed a
    second time."""
    for error in errors:
        flash(error, "danger")
    return _form(edition, typed=request.form), 400


@editions_bp.route("/admin/editions", methods=["GET"])
@role_required(*PANEL_ROLES)
def admin_index():
    editions = editions_service.list_all()
    current = editions_service.current()
    counts = {e.id: editions_service.event_count(e) for e in editions}
    # Every button is drawn only for the accounts the screen it opens lets
    # in, the ones of a row asked about the edition of that row, so a policy
    # that answers per edition hides a button where its screen would 403.
    return render_template(
        "editions/admin/list.html",
        editions=editions,
        current=current,
        counts=counts,
        may_add=_may("editions.admin_new"),
        may=_may,
    )


@editions_bp.route("/admin/editions/new", methods=["GET", "POST"])
@role_required(*PANEL_ROLES)
def admin_new():
    if request.method == "POST":
        data = edition_form_data(request.form)
        if not data["name"]:
            return _refused(None, [_("Name is required.")])
        # The form locks the flag for an account that may not say which
        # edition is current, so a flag sent anyway is refused.
        may_flag = _may_flag_current()
        if data["is_current"] and not may_flag:
            abort(403)
        errors = _address_errors(data)
        if errors:
            return _refused(None, errors)
        # With no published edition flagged, the published one that starts
        # last is current, so a new one can take over by its dates alone.
        # The service works out whether it would, saving nothing, and the
        # save goes back to the form with the reason, as a save of the edit
        # form that would move the current edition does.
        if not may_flag and editions_service.current_moves_if_added(data):
            return _refused(
                None,
                [
                    _(
                        "Nothing was saved. Published as it is, this edition would "
                        "be the current one, and your account does not change "
                        "which edition is current. Save it as a draft instead."
                    )
                ],
            )
        edition = editions_service.save(None, data)
        flash(_("Added %(name)s.", name=edition.name), "success")
        return redirect(url_for("editions.admin_index"))
    return _form(None)


@editions_bp.route("/admin/editions/<int:edition_id>/edit", methods=["GET", "POST"])
@role_required(*PANEL_ROLES)
def admin_edit(edition_id):
    edition = Edition.query.get_or_404(edition_id)
    if request.method == "POST":
        data = edition_form_data(request.form)
        if not data["name"]:
            return _refused(edition, [_("Name is required.")])
        # The form locks what would say which edition is current for an
        # account that may not say it, so a save that says it anyway, from
        # a crafted or a stale form, is refused whatever policy decides.
        if not _may_flag_current(edition) and _moves_the_current_edition(edition, data):
            abort(403)
        # Checked before anything changes, so a refused address leaves the
        # whole edition as it was.
        errors = _address_errors(data)
        if errors:
            return _refused(edition, errors)
        if data["slug"] and data["slug"] != edition.slug:
            data["slug"] = editions_service.unique_slug(
                data["slug"], exclude_id=edition.id
            )
        editions_service.save(edition, data)
        flash(_("Updated %(name)s.", name=edition.name), "success")
        return redirect(url_for("editions.admin_index"))
    return _form(edition)


@editions_bp.route("/admin/editions/<int:edition_id>/current", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_set_current(edition_id):
    edition = Edition.query.get_or_404(edition_id)
    editions_service.set_current(edition)
    flash(_("%(name)s is now the current edition.", name=edition.name), "success")
    return redirect(url_for("editions.admin_index"))


@editions_bp.route("/admin/editions/<int:edition_id>/adopt", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_adopt(edition_id):
    edition = Edition.query.get_or_404(edition_id)
    moved = editions_service.adopt_events(edition)
    if moved:
        flash(
            ngettext(
                "Attached %(num)s event dated within %(name)s.",
                "Attached %(num)s events dated within %(name)s.",
                moved,
                name=edition.name,
            ),
            "success",
        )
    else:
        flash(
            _("No unassigned events dated within %(name)s.", name=edition.name), "info"
        )
    return redirect(url_for("editions.admin_index"))


# =====================================================================
# ADMIN — the edition's photo gallery
# =====================================================================
def _photo_kind():
    kind = (request.args.get("kind") or "photo").strip()
    return "poster" if kind == "poster" else "photo"


@editions_bp.route("/admin/editions/<int:edition_id>/photos", methods=["GET"])
@role_required(*PANEL_ROLES)
def admin_photos(edition_id):
    edition = Edition.query.get_or_404(edition_id)
    kind = _photo_kind()
    photos = editions_service.photos(edition, kind)
    chosen = {p.media_id for p in photos}
    # Photos are chosen from the gallery; posters from the whole image library
    # (posters usually live outside the public gallery).
    try:
        if kind == "poster":
            library = [m for m in media_service.list_public_recent() if m.is_image]
        else:
            library = media_service.list_public_images(1000)
    except Exception:
        library = []
    available = [m for m in library if m.id not in chosen]
    return render_template(
        "editions/admin/photos.html",
        edition=edition,
        photos=photos,
        available=available,
        kind=kind,
    )


@editions_bp.route("/admin/editions/<int:edition_id>/photos/attach", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_photos_attach(edition_id):
    edition = Edition.query.get_or_404(edition_id)
    kind = _photo_kind()
    ids = request.form.getlist("media_ids")
    added = editions_service.attach_photos(edition, ids, kind) if ids else 0
    flash(
        ngettext("Added %(num)s item.", "Added %(num)s items.", added)
        if added
        else _("Nothing selected."),
        "success" if added else "info",
    )
    return redirect(url_for("editions.admin_photos", edition_id=edition_id, kind=kind))


@editions_bp.route(
    "/admin/editions/<int:edition_id>/photos/<int:media_id>/detach", methods=["POST"]
)
@role_required(*PANEL_ROLES)
def admin_photos_detach(edition_id, media_id):
    edition = Edition.query.get_or_404(edition_id)
    kind = _photo_kind()
    editions_service.detach_photo(edition, media_id, kind)
    flash(_("Removed from this edition."), "success")
    return redirect(url_for("editions.admin_photos", edition_id=edition_id, kind=kind))


@editions_bp.route("/admin/editions/<int:edition_id>/photos/reorder", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_photos_reorder(edition_id):
    edition = Edition.query.get_or_404(edition_id)
    order = request.form.get("order", "")
    ids = [x for x in order.split(",") if x.strip().isdigit()]
    if ids:
        editions_service.reorder_photos(edition, ids, _photo_kind())
    return ("", 204)


# =====================================================================
# ADMIN — the edition's sponsors
# =====================================================================
@editions_bp.route("/admin/editions/<int:edition_id>/sponsors", methods=["GET"])
@role_required(*PANEL_ROLES)
def admin_sponsors(edition_id):
    edition = Edition.query.get_or_404(edition_id)
    sponsors = editions_service.sponsors(edition)
    chosen = {s.partner_id for s in sponsors}
    try:
        library = partners_service.all_partners()
    except Exception:
        library = []
    available = [p for p in library if p.id not in chosen]
    return render_template(
        "editions/admin/sponsors.html",
        edition=edition,
        sponsors=sponsors,
        available=available,
    )


@editions_bp.route("/admin/editions/<int:edition_id>/sponsors/attach", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_sponsors_attach(edition_id):
    edition = Edition.query.get_or_404(edition_id)
    ids = request.form.getlist("partner_ids")
    added = editions_service.attach_sponsors(edition, ids) if ids else 0
    flash(
        ngettext("Added %(num)s sponsor.", "Added %(num)s sponsors.", added)
        if added
        else _("Nothing selected."),
        "success" if added else "info",
    )
    return redirect(url_for("editions.admin_sponsors", edition_id=edition_id))


@editions_bp.route(
    "/admin/editions/<int:edition_id>/sponsors/<int:partner_id>/detach",
    methods=["POST"],
)
@role_required(*PANEL_ROLES)
def admin_sponsors_detach(edition_id, partner_id):
    edition = Edition.query.get_or_404(edition_id)
    editions_service.detach_sponsor(edition, partner_id)
    flash(_("Sponsor removed from this edition."), "success")
    return redirect(url_for("editions.admin_sponsors", edition_id=edition_id))


@editions_bp.route("/admin/editions/<int:edition_id>/delete", methods=["POST"])
@role_required(*PANEL_ROLES)
def admin_delete(edition_id):
    edition = Edition.query.get_or_404(edition_id)
    name = edition.name
    editions_service.remove(edition)
    flash(
        _("Removed %(name)s. Its events are kept without an edition.", name=name),
        "success",
    )
    return redirect(url_for("editions.admin_index"))
