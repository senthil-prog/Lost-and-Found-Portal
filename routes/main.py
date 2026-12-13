import os
import uuid
from flask import (
    Blueprint,
    render_template,
    session,
    flash,
    request,
    redirect,
    url_for,
    current_app,
    send_from_directory,
)
from werkzeug.utils import secure_filename
from mysql.connector import Error as MySQLError
from routes.auth import login_required, admin_required
from models.item import ItemModel
from models.notification import NotificationModel
from models.claim import ClaimModel
from models.match import MatchModel
from models.matching_engine import MatchingEngine

main_bp = Blueprint("main", __name__)

ITEM_CATEGORIES = [
    "Mobile",
    "Laptop",
    "Wallet",
    "ID Card",
    "Books",
    "Keys",
    "Bag",
    "Other",
]


def _allowed_file(filename):
    """Check if the uploaded file has an allowed image extension."""
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config.get("ALLOWED_EXTENSIONS", set())


def _parse_coord(value):
    """Parse optional latitude/longitude string to float or None."""
    if not value or not value.strip():
        return None
    try:
        return float(value.strip())
    except ValueError:
        return None


@main_bp.route("/")
def index():
    """Render the CampusFind home page."""
    return render_template("index.html")


@main_bp.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    """Serve uploaded item images."""
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)


@main_bp.route("/dashboard")
@login_required
def dashboard():
    """Render the student dashboard with real MySQL statistics and AI item matches."""
    stats = {"total_lost": 0, "total_found": 0, "total_recovered": 0}
    recent_reports = []
    notifications = []
    possible_matches = []

    try:
        stats = ItemModel.get_dashboard_stats()
        recent_reports = ItemModel.get_recent_reports(limit=5)
        MatchModel.sync_matches_for_user(session["user_id"])
        possible_matches = MatchModel.get_matches_for_user(session["user_id"], limit=6)
        notifications = NotificationModel.get_latest_for_user(
            session["user_id"], limit=5
        )
    except MySQLError:
        flash("Could not load live dashboard data from MySQL.", "warning")

    return render_template(
        "dashboard.html",
        user_name=session.get("user_name"),
        user_usn=session.get("user_usn"),
        stats=stats,
        recent_reports=recent_reports,
        possible_matches=possible_matches,
        notifications=notifications,
        active_page="dashboard",
    )


@main_bp.route("/report-lost", methods=["GET", "POST"])
@login_required
def report_lost():
    """Render and handle the Report Lost Item form."""
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        reported_date = request.form.get("reported_date", "").strip()
        reported_time = request.form.get("reported_time", "").strip()
        location_name = request.form.get("location_name", "").strip()
        latitude = _parse_coord(request.form.get("latitude", ""))
        longitude = _parse_coord(request.form.get("longitude", ""))
        contact_details = request.form.get("contact_details", "").strip()

        errors = []
        if not title:
            errors.append("Item name is required.")
        if category not in ITEM_CATEGORIES:
            errors.append("Please select a valid item category.")
        if not description:
            errors.append("Item description is required.")
        if not reported_date:
            errors.append("Date lost is required.")
        if not location_name:
            errors.append("College campus location is required.")
        if not contact_details:
            errors.append("Contact details are required.")

        image_filename = None
        file = request.files.get("item_image")
        if file and file.filename:
            if not _allowed_file(file.filename):
                errors.append("Invalid image format. Allowed: png, jpg, jpeg, gif, webp.")
            else:
                safe_name = secure_filename(file.filename)
                image_filename = f"{uuid.uuid4().hex}_{safe_name}"

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "report_lost.html",
                categories=ITEM_CATEGORIES,
                form_data=request.form,
                google_maps_api_key=current_app.config.get("GOOGLE_MAPS_API_KEY", ""),
                active_page="report_lost",
            )

        if image_filename and file:
            file.save(os.path.join(current_app.config["UPLOAD_FOLDER"], image_filename))

        strong_match_count = 0
        try:
            new_item_id = ItemModel.create_item(
                user_id=session["user_id"],
                title=title,
                category=category,
                description=description,
                item_type="lost",
                location_name=location_name,
                latitude=latitude,
                longitude=longitude,
                image_path=image_filename,
                reported_date=reported_date,
                reported_time=reported_time,
                contact_details=contact_details,
            )
            NotificationModel.create_notification(
                session["user_id"],
                "Lost Item Reported",
                f"Your lost item report '{title}' at {location_name} has been published.",
            )
            new_item = ItemModel.get_item_by_id(new_item_id)
            if new_item:
                synced = MatchModel.sync_matches_for_item(new_item, notify_strong=True)
                strong_match_count = sum(
                    1
                    for m in synced
                    if m["match_score"] >= MatchingEngine.STRONG_MATCH_THRESHOLD
                )
        except MySQLError:
            flash("Database error while saving your report. Please try again.", "danger")
            return render_template(
                "report_lost.html",
                categories=ITEM_CATEGORIES,
                form_data=request.form,
                google_maps_api_key=current_app.config.get("GOOGLE_MAPS_API_KEY", ""),
                active_page="report_lost",
            )

        flash("Lost item reported successfully! It is now visible in Lost Items and on the Campus Map.", "success")
        if strong_match_count:
            flash(
                f"AI Matching found {strong_match_count} strong match(es) for your lost item! View them on your Dashboard.",
                "info",
            )
        return redirect(url_for("main.my_reports"))

    return render_template(
        "report_lost.html",
        categories=ITEM_CATEGORIES,
        form_data={},
        google_maps_api_key=current_app.config.get("GOOGLE_MAPS_API_KEY", ""),
        active_page="report_lost",
    )


@main_bp.route("/report-found", methods=["GET", "POST"])
@login_required
def report_found():
    """Render and handle the Report Found Item form."""
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        reported_date = request.form.get("reported_date", "").strip()
        reported_time = request.form.get("reported_time", "").strip()
        location_name = request.form.get("location_name", "").strip()
        latitude = _parse_coord(request.form.get("latitude", ""))
        longitude = _parse_coord(request.form.get("longitude", ""))
        contact_details = request.form.get("contact_details", "").strip()

        errors = []
        if not title:
            errors.append("Item name is required.")
        if category not in ITEM_CATEGORIES:
            errors.append("Please select a valid item category.")
        if not description:
            errors.append("Item description is required.")
        if not reported_date:
            errors.append("Date found is required.")
        if not location_name:
            errors.append("Found location is required.")
        if not contact_details:
            errors.append("Contact information is required.")

        image_filename = None
        file = request.files.get("item_image")
        if file and file.filename:
            if not _allowed_file(file.filename):
                errors.append("Invalid image format. Allowed: png, jpg, jpeg, gif, webp.")
            else:
                safe_name = secure_filename(file.filename)
                image_filename = f"{uuid.uuid4().hex}_{safe_name}"

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "report_found.html",
                categories=ITEM_CATEGORIES,
                form_data=request.form,
                google_maps_api_key=current_app.config.get("GOOGLE_MAPS_API_KEY", ""),
                active_page="report_found",
            )

        if image_filename and file:
            file.save(os.path.join(current_app.config["UPLOAD_FOLDER"], image_filename))

        strong_match_count = 0
        try:
            new_item_id = ItemModel.create_item(
                user_id=session["user_id"],
                title=title,
                category=category,
                description=description,
                item_type="found",
                location_name=location_name,
                latitude=latitude,
                longitude=longitude,
                image_path=image_filename,
                reported_date=reported_date,
                reported_time=reported_time,
                contact_details=contact_details,
            )
            NotificationModel.create_notification(
                session["user_id"],
                "Found Item Reported",
                f"Your found item report '{title}' at {location_name} has been published.",
            )
            # Store AI matches in MySQL and notify owners on strong matches
            new_item = ItemModel.get_item_by_id(new_item_id)
            if new_item:
                synced = MatchModel.sync_matches_for_item(new_item, notify_strong=True)
                strong_match_count = sum(
                    1
                    for m in synced
                    if m["match_score"] >= MatchingEngine.STRONG_MATCH_THRESHOLD
                )
        except MySQLError:
            flash("Database error while saving your report. Please try again.", "danger")
            return render_template(
                "report_found.html",
                categories=ITEM_CATEGORIES,
                form_data=request.form,
                google_maps_api_key=current_app.config.get("GOOGLE_MAPS_API_KEY", ""),
                active_page="report_found",
            )

        flash("Found item reported successfully! It is now visible in Search Items and on the Campus Map.", "success")
        if strong_match_count:
            flash(
                f"AI Matching detected {strong_match_count} strong match(es) and notified the potential owner(s).",
                "info",
            )
        return redirect(url_for("main.my_reports"))

    return render_template(
        "report_found.html",
        categories=ITEM_CATEGORIES,
        form_data={},
        google_maps_api_key=current_app.config.get("GOOGLE_MAPS_API_KEY", ""),
        active_page="report_found",
    )


@main_bp.route("/search")
@login_required
def search_items():
    """Render Lost & Found items with full search and filter support."""
    item_type = request.args.get("type", "").strip()
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    location = request.args.get("location", "").strip()
    reported_date = request.args.get("date", "").strip()

    items = []
    try:
        items = ItemModel.get_items(
            item_type=item_type or None,
            search_query=query or None,
            category=category or None,
            location=location or None,
            reported_date=reported_date or None,
        )
    except MySQLError:
        flash("Unable to load items from MySQL.", "warning")

    return render_template(
        "search.html",
        items=items,
        categories=ITEM_CATEGORIES,
        item_type=item_type,
        query=query,
        category=category,
        location=location,
        reported_date=reported_date,
        active_page="search",
    )


@main_bp.route("/items/<int:item_id>")
@login_required
def item_detail(item_id):
    """Render full item details, genuine matches, and secure contact request form."""
    item = None
    matches = []
    try:
        item = ItemModel.get_item_by_id(item_id)
        if not item:
            flash("Item not found.", "warning")
            return redirect(url_for("main.search_items"))
        matches = ItemModel.find_matches(item, limit=5)
        for match_item in matches:
            match_item["match_id"] = MatchModel.get_or_create_match(item, match_item)
    except MySQLError:
        flash("Unable to load item details from MySQL.", "danger")
        return redirect(url_for("main.search_items"))

    return render_template(
        "item_detail.html",
        item=item,
        matches=matches,
        active_page="search",
    )


@main_bp.route("/matches/<int:match_id>")
@login_required
def match_detail(match_id):
    """Render full AI similarity breakdown, item comparison, and secure claim request."""
    try:
        match = MatchModel.get_match_by_id(match_id, current_user_id=session["user_id"])
        if not match:
            flash("Match record not found.", "warning")
            return redirect(url_for("main.dashboard"))

        is_participant = session["user_id"] in (
            match["lost_user_id"],
            match["found_user_id"],
        )
        if is_participant and match["status"] == "pending":
            MatchModel.update_status(match_id, "viewed")
            match["status"] = "viewed"

        target_item = match["claim_target_item"]
        already_claimed = ClaimModel.has_active_claim(
            target_item["id"], session["user_id"]
        )
    except MySQLError:
        flash("Unable to load match details from MySQL.", "danger")
        return redirect(url_for("main.dashboard"))

    return render_template(
        "match_detail.html",
        match=match,
        is_participant=is_participant,
        already_claimed=already_claimed,
        active_page="dashboard",
    )


@main_bp.route("/matches/<int:match_id>/claim", methods=["POST"])
@login_required
def claim_match(match_id):
    """Submit a secure ownership claim request directly from a match detail view."""
    identifying_details = request.form.get("identifying_details", "").strip()
    if len(identifying_details) < 10:
        flash(
            "Please provide at least 10 characters of identifying details to prove ownership.",
            "danger",
        )
        return redirect(url_for("main.match_detail", match_id=match_id))

    try:
        match = MatchModel.get_match_by_id(match_id, current_user_id=session["user_id"])
        if not match:
            flash("Match record not found.", "warning")
            return redirect(url_for("main.dashboard"))

        target_item = match["claim_target_item"]
        if target_item["user_id"] == session["user_id"]:
            flash("You cannot submit a claim against your own item report.", "info")
            return redirect(url_for("main.match_detail", match_id=match_id))

        if ClaimModel.has_active_claim(target_item["id"], session["user_id"]):
            flash("You have already submitted an active claim for this item.", "info")
            return redirect(url_for("main.match_detail", match_id=match_id))

        ClaimModel.create_claim(target_item["id"], session["user_id"], identifying_details)
        MatchModel.update_status(match_id, "claimed")
        NotificationModel.create_notification(
            target_item["user_id"],
            f"New Match Claim for '{target_item['title']}'",
            (
                f"{session.get('user_name')} submitted a secure ownership claim "
                f"via a {match['match_score']}% AI match. Review it in My Reports."
            ),
        )
    except MySQLError:
        flash("Database error while submitting your secure claim request.", "danger")
        return redirect(url_for("main.match_detail", match_id=match_id))

    flash(
        "Secure claim request submitted! The item reporter and campus admin have been notified.",
        "success",
    )
    return redirect(url_for("main.match_detail", match_id=match_id))


@main_bp.route("/matches/<int:match_id>/dismiss", methods=["POST"])
@login_required
def dismiss_match(match_id):
    """Dismiss a suggested match from the student's dashboard."""
    try:
        match = MatchModel.get_match_by_id(match_id, current_user_id=session["user_id"])
        if not match:
            flash("Match record not found.", "warning")
            return redirect(url_for("main.dashboard"))

        if session["user_id"] not in (match["lost_user_id"], match["found_user_id"]):
            flash("Unauthorized action.", "danger")
            return redirect(url_for("main.dashboard"))

        MatchModel.update_status(match_id, "dismissed")
        flash("Suggested match dismissed from your dashboard.", "info")
    except MySQLError:
        flash("Unable to dismiss match right now.", "danger")

    return redirect(url_for("main.dashboard"))


@main_bp.route("/items/<int:item_id>/contact", methods=["POST"])
@login_required
def contact_owner(item_id):
    """Send a secure contact request to the item owner without exposing private details."""
    message = request.form.get("message", "").strip()
    if not message:
        flash("Please enter a message for the item owner.", "danger")
        return redirect(url_for("main.item_detail", item_id=item_id))

    try:
        item = ItemModel.get_item_by_id(item_id)
        if not item:
            flash("Item not found.", "warning")
            return redirect(url_for("main.search_items"))
        if item["user_id"] == session["user_id"]:
            flash("You cannot send a contact request for your own report.", "info")
            return redirect(url_for("main.item_detail", item_id=item_id))

        ItemModel.create_contact_request(
            item_id=item_id,
            sender_id=session["user_id"],
            receiver_id=item["user_id"],
            message=message,
        )
        NotificationModel.create_notification(
            item["user_id"],
            f"Contact Request for '{item['title']}'",
            f"{session.get('user_name')} sent a message: {message}",
        )
    except MySQLError:
        flash("Database error while sending contact request.", "danger")
        return redirect(url_for("main.item_detail", item_id=item_id))

    flash("Secure contact request sent to the owner!", "success")
    return redirect(url_for("main.item_detail", item_id=item_id))


@main_bp.route("/items/<int:item_id>/claim", methods=["POST"])
@login_required
def submit_claim(item_id):
    """Submit an ownership claim with identifying details."""
    identifying_details = request.form.get("identifying_details", "").strip()
    if not identifying_details:
        flash("Please provide identifying details to prove ownership.", "danger")
        return redirect(url_for("main.item_detail", item_id=item_id))

    try:
        item = ItemModel.get_item_by_id(item_id)
        if not item:
            flash("Item not found.", "warning")
            return redirect(url_for("main.search_items"))
        if item["user_id"] == session["user_id"]:
            flash("You cannot claim your own reported item.", "info")
            return redirect(url_for("main.item_detail", item_id=item_id))

        ClaimModel.create_claim(item_id, session["user_id"], identifying_details)
        NotificationModel.create_notification(
            item["user_id"],
            f"New Ownership Claim for '{item['title']}'",
            f"{session.get('user_name')} submitted a claim request. Review it in My Reports.",
        )
    except MySQLError:
        flash("Database error while submitting your claim.", "danger")
        return redirect(url_for("main.item_detail", item_id=item_id))

    flash("Ownership claim submitted! The reporter and admin have been notified.", "success")
    return redirect(url_for("main.item_detail", item_id=item_id))


@main_bp.route("/items/<int:item_id>/claims")
@login_required
def item_claims(item_id):
    """Allow the item reporter or admin to review claims for an item."""
    try:
        item = ItemModel.get_item_by_id(item_id)
        if not item:
            flash("Item not found.", "warning")
            return redirect(url_for("main.search_items"))

        is_owner = item["user_id"] == session["user_id"]
        is_admin = session.get("user_role") == "admin"
        if not (is_owner or is_admin):
            flash("Unauthorized: Only the reporter or an admin can review claims.", "danger")
            return redirect(url_for("main.item_detail", item_id=item_id))

        claims = ClaimModel.get_claims_for_item(item_id)
    except MySQLError:
        flash("Unable to load claims from MySQL.", "danger")
        return redirect(url_for("main.item_detail", item_id=item_id))

    return render_template(
        "item_claims.html",
        item=item,
        claims=claims,
        active_page="my_reports",
    )


@main_bp.route("/claims/<int:claim_id>/verify", methods=["POST"])
@admin_required
def verify_claim(claim_id):
    """Admin verifies ownership of a claim."""
    notes = request.form.get("verification_notes", "").strip()
    try:
        claim = ClaimModel.get_claim_by_id(claim_id)
        if not claim:
            flash("Claim not found.", "warning")
            return redirect(url_for("main.admin_dashboard"))

        ClaimModel.verify_claim(claim_id, session["user_id"], notes)
        NotificationModel.create_notification(
            claim["claimant_id"],
            f"Claim Verified for '{claim['item_title']}'",
            "An administrator has verified your ownership claim.",
        )
    except MySQLError:
        flash("Database error while verifying claim.", "danger")
        return redirect(url_for("main.admin_dashboard"))

    flash("Claim ownership verified.", "success")
    return redirect(request.referrer or url_for("main.admin_dashboard"))


@main_bp.route("/claims/<int:claim_id>/return", methods=["POST"])
@login_required
def return_claim(claim_id):
    """Mark a verified claim/item as Returned (reporter or admin only)."""
    notes = request.form.get("verification_notes", "").strip()
    try:
        claim = ClaimModel.get_claim_by_id(claim_id)
        if not claim:
            flash("Claim not found.", "warning")
            return redirect(url_for("main.dashboard"))

        is_owner = claim["item_owner_id"] == session["user_id"]
        is_admin = session.get("user_role") == "admin"
        if not (is_owner or is_admin):
            flash("Unauthorized action.", "danger")
            return redirect(url_for("main.dashboard"))

        ClaimModel.mark_returned(claim_id, notes)
        NotificationModel.create_notification(
            claim["claimant_id"],
            f"Item Returned: '{claim['item_title']}'",
            "Your item has been marked as Returned.",
        )
    except MySQLError:
        flash("Database error while marking item as returned.", "danger")
        return redirect(request.referrer or url_for("main.dashboard"))

    flash("Item status updated to Returned and recovery date recorded.", "success")
    return redirect(request.referrer or url_for("main.dashboard"))


@main_bp.route("/claims/<int:claim_id>/reject", methods=["POST"])
@login_required
def reject_claim(claim_id):
    """Reject a claim (reporter or admin only)."""
    notes = request.form.get("verification_notes", "").strip()
    try:
        claim = ClaimModel.get_claim_by_id(claim_id)
        if not claim:
            flash("Claim not found.", "warning")
            return redirect(url_for("main.dashboard"))

        is_owner = claim["item_owner_id"] == session["user_id"]
        is_admin = session.get("user_role") == "admin"
        if not (is_owner or is_admin):
            flash("Unauthorized action.", "danger")
            return redirect(url_for("main.dashboard"))

        ClaimModel.reject_claim(claim_id, notes)
        NotificationModel.create_notification(
            claim["claimant_id"],
            f"Claim Update for '{claim['item_title']}'",
            "Your ownership claim was not approved.",
        )
    except MySQLError:
        flash("Database error while rejecting claim.", "danger")
        return redirect(request.referrer or url_for("main.dashboard"))

    flash("Claim rejected.", "info")
    return redirect(request.referrer or url_for("main.dashboard"))


@main_bp.route("/campus-map")
@login_required
def campus_map():
    """Render the Campus Live Map with markers for active reported items."""
    markers = []
    try:
        raw_markers = ItemModel.get_map_markers()
        for m in raw_markers:
            markers.append(
                {
                    "id": m["id"],
                    "title": m["title"],
                    "description": m["description"] or "",
                    "category": m["category"],
                    "item_type": m["item_type"],
                    "status": m["status"],
                    "location_name": m["location_name"],
                    "lat": float(m["latitude"]),
                    "lng": float(m["longitude"]),
                    "image_url": url_for("main.uploaded_file", filename=m["image_path"])
                    if m.get("image_path")
                    else "",
                    "reported_date": str(m["reported_date"]),
                }
            )
    except MySQLError:
        flash("Unable to load map markers from MySQL.", "warning")

    campus_center = {
        "lat": current_app.config.get("CAMPUS_CENTER_LAT", 12.9716),
        "lng": current_app.config.get("CAMPUS_CENTER_LNG", 77.5946),
    }

    return render_template(
        "campus_map.html",
        markers=markers,
        categories=ITEM_CATEGORIES,
        campus_center=campus_center,
        google_maps_api_key=current_app.config.get("GOOGLE_MAPS_API_KEY", ""),
        active_page="campus_map",
    )


@main_bp.route("/my-reports")
@login_required
def my_reports():
    """Render the logged-in student's own reports."""
    reports = []
    try:
        reports = ItemModel.get_items_by_user(session["user_id"])
    except MySQLError:
        flash("Unable to load your reports from MySQL.", "warning")

    return render_template(
        "my_reports.html",
        reports=reports,
        active_page="my_reports",
    )


@main_bp.route("/my-reports/<int:item_id>/recover", methods=["POST"])
@login_required
def recover_report(item_id):
    """Mark a student's own report as recovered."""
    try:
        updated = ItemModel.mark_recovered(item_id, session["user_id"])
        if updated:
            flash("Item marked as recovered!", "success")
        else:
            flash("Report not found or you do not have permission to update it.", "danger")
    except MySQLError:
        flash("Database error while updating report.", "danger")
    return redirect(url_for("main.my_reports"))


@main_bp.route("/my-reports/<int:item_id>/delete", methods=["POST"])
@login_required
def delete_report(item_id):
    """Delete a student's own report."""
    try:
        deleted = ItemModel.delete_user_item(item_id, session["user_id"])
        if deleted:
            flash("Report deleted successfully.", "info")
        else:
            flash("Report not found or you do not have permission to delete it.", "danger")
    except MySQLError:
        flash("Database error while deleting report.", "danger")
    return redirect(url_for("main.my_reports"))


@main_bp.route("/notifications")
@login_required
def notifications_page():
    """Render the logged-in user's notification history."""
    notifications = []
    try:
        notifications = NotificationModel.get_all_for_user(session["user_id"])
    except MySQLError:
        flash("Unable to load notifications from MySQL.", "warning")

    return render_template(
        "notifications.html",
        notifications=notifications,
        active_page="notifications",
    )


@main_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notification_id):
    """Mark a single notification as read."""
    try:
        NotificationModel.mark_as_read(notification_id, session["user_id"])
    except MySQLError:
        flash("Unable to update notification.", "danger")
    return redirect(url_for("main.notifications_page"))


@main_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    """Mark all notifications for the logged-in user as read."""
    try:
        NotificationModel.mark_all_as_read(session["user_id"])
        flash("All notifications marked as read.", "info")
    except MySQLError:
        flash("Unable to update notifications.", "danger")
    return redirect(url_for("main.notifications_page"))


@main_bp.route("/profile")
@login_required
def profile():
    """Render the My Profile page."""
    return render_template("section_placeholder.html", title="My Profile", active_page="profile")



