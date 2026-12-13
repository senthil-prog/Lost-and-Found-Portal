import json
from database.db import get_db_connection
from models.matching_engine import MatchingEngine
from models.notification import NotificationModel


ITEM_MATCHES_DDL = """
CREATE TABLE IF NOT EXISTS item_matches (
    id INT AUTO_INCREMENT PRIMARY KEY,
    lost_item_id INT NOT NULL,
    found_item_id INT NOT NULL,
    match_score TINYINT UNSIGNED NOT NULL,
    name_score TINYINT UNSIGNED NOT NULL DEFAULT 0,
    description_score TINYINT UNSIGNED NOT NULL DEFAULT 0,
    category_score TINYINT UNSIGNED NOT NULL DEFAULT 0,
    location_score TINYINT UNSIGNED NOT NULL DEFAULT 0,
    match_reasons TEXT NULL,
    status ENUM('pending', 'viewed', 'claimed', 'dismissed') NOT NULL DEFAULT 'pending',
    notified_lost_owner BOOLEAN NOT NULL DEFAULT FALSE,
    notified_found_owner BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_lost_found_pair (lost_item_id, found_item_id),
    INDEX idx_item_matches_lost (lost_item_id, match_score),
    INDEX idx_item_matches_found (found_item_id, match_score),
    INDEX idx_item_matches_score (match_score),
    CONSTRAINT fk_matches_lost_item FOREIGN KEY (lost_item_id) REFERENCES items(id) ON DELETE CASCADE,
    CONSTRAINT fk_matches_found_item FOREIGN KEY (found_item_id) REFERENCES items(id) ON DELETE CASCADE
)
"""


def _parse_reasons(raw_reasons):
    """Safely deserialize JSON match reasons from MySQL."""
    if not raw_reasons:
        return []
    if isinstance(raw_reasons, list):
        return raw_reasons
    try:
        parsed = json.loads(raw_reasons)
        return parsed if isinstance(parsed, list) else [str(parsed)]
    except (TypeError, ValueError):
        return [str(raw_reasons)]


class MatchModel:
    """Data access layer for persisted AI-powered lost & found item matches."""

    @staticmethod
    def ensure_table_exists():
        """Ensure the `item_matches` table exists in an existing MySQL database."""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(ITEM_MATCHES_DDL)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def upsert_match(lost_item_id, found_item_id, metrics):
        """Insert or update a match result in MySQL and return the stored row."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        reasons_json = json.dumps(metrics.get("reasons", []))
        try:
            cursor.execute(
                """
                INSERT INTO item_matches (
                    lost_item_id, found_item_id, match_score,
                    name_score, description_score, category_score, location_score,
                    match_reasons
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    match_score = VALUES(match_score),
                    name_score = VALUES(name_score),
                    description_score = VALUES(description_score),
                    category_score = VALUES(category_score),
                    location_score = VALUES(location_score),
                    match_reasons = VALUES(match_reasons),
                    id = LAST_INSERT_ID(id)
                """,
                (
                    lost_item_id,
                    found_item_id,
                    metrics["match_score"],
                    metrics["name_score"],
                    metrics["description_score"],
                    metrics["category_score"],
                    metrics["location_score"],
                    reasons_json,
                ),
            )
            match_id = cursor.lastrowid
            conn.commit()
            cursor.execute(
                """
                SELECT id, lost_item_id, found_item_id, match_score,
                       name_score, description_score, category_score, location_score,
                       match_reasons, status, notified_lost_owner, notified_found_owner
                FROM item_matches
                WHERE id = %s
                LIMIT 1
                """,
                (match_id,),
            )
            row = cursor.fetchone()
            if row:
                row["reasons"] = _parse_reasons(row.get("match_reasons"))
                row["confidence_label"] = MatchingEngine.classify_confidence(row["match_score"])
            return row
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def _mark_notified(match_id, lost_owner=False, found_owner=False):
        """Record which owners have been notified for a strong match pair."""
        if not lost_owner and not found_owner:
            return
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            updates = []
            if lost_owner:
                updates.append("notified_lost_owner = TRUE")
            if found_owner:
                updates.append("notified_found_owner = TRUE")
            cursor.execute(
                f"UPDATE item_matches SET {', '.join(updates)} WHERE id = %s",
                (match_id,),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @classmethod
    def sync_matches_for_item(cls, item, min_score=None, notify_strong=True):
        """Compare an item with active opposite-type items, store matches, and notify on strong matches."""
        if not item:
            return []
        if min_score is None:
            min_score = MatchingEngine.MIN_MATCH_SCORE

        cls.ensure_table_exists()
        opposite_type = "found" if item["item_type"] == "lost" else "lost"
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT i.*, u.full_name AS reporter_name
                FROM items i
                JOIN users u ON i.user_id = u.id
                WHERE i.item_type = %s
                  AND i.id != %s
                  AND i.status IN ('open', 'claim_requested', 'verified')
                ORDER BY i.created_at DESC
                """,
                (opposite_type, item["id"]),
            )
            candidates = cursor.fetchall()
        finally:
            cursor.close()

        stored_matches = []
        for cand in candidates:
            if item["item_type"] == "lost":
                lost_item, found_item = item, cand
            else:
                lost_item, found_item = cand, item

            metrics = MatchingEngine.compare_items(lost_item, found_item)
            if metrics["match_score"] < min_score:
                continue

            stored = cls.upsert_match(lost_item["id"], found_item["id"], metrics)
            if not stored:
                continue

            stored_matches.append(stored)

            if (
                notify_strong
                and metrics["is_strong"]
                and lost_item["user_id"] != found_item["user_id"]
            ):
                mark_lost = False
                mark_found = False
                if not stored["notified_lost_owner"]:
                    NotificationModel.create_notification(
                        lost_item["user_id"],
                        f"Strong AI Match Found ({metrics['match_score']}%)",
                        (
                            f"Found item '{found_item['title']}' at {found_item['location_name']} "
                            f"strongly matches your lost '{lost_item['title']}'. "
                            "Check your dashboard to view match details and submit a claim."
                        ),
                    )
                    mark_lost = True
                if not stored["notified_found_owner"]:
                    NotificationModel.create_notification(
                        found_item["user_id"],
                        f"Strong AI Match Found ({metrics['match_score']}%)",
                        (
                            f"Lost item '{lost_item['title']}' reported near {lost_item['location_name']} "
                            f"strongly matches the '{found_item['title']}' you found."
                        ),
                    )
                    mark_found = True
                cls._mark_notified(stored["id"], lost_owner=mark_lost, found_owner=mark_found)

        stored_matches.sort(key=lambda m: m["match_score"], reverse=True)
        return stored_matches

    @classmethod
    def sync_matches_for_user(cls, user_id):
        """Ensure all active reports belonging to user_id have up-to-date stored matches."""
        cls.ensure_table_exists()
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT i.*, u.full_name AS reporter_name
                FROM items i
                JOIN users u ON i.user_id = u.id
                WHERE i.user_id = %s
                  AND i.status IN ('open', 'claim_requested', 'verified')
                ORDER BY i.created_at DESC
                """,
                (user_id,),
            )
            user_items = cursor.fetchall()
        finally:
            cursor.close()

        for item in user_items:
            cls.sync_matches_for_item(item, notify_strong=True)

    @classmethod
    def get_matches_for_user(cls, user_id, limit=6):
        """Return stored AI matches relevant to the logged-in student for the dashboard."""
        cls.ensure_table_exists()
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT
                    m.id, m.lost_item_id, m.found_item_id,
                    m.match_score, m.name_score, m.description_score,
                    m.category_score, m.location_score, m.match_reasons,
                    m.status, m.created_at, m.updated_at,
                    l.user_id AS lost_user_id, l.title AS lost_title,
                    l.category AS lost_category, l.description AS lost_description,
                    l.location_name AS lost_location, l.reported_date AS lost_date,
                    l.image_path AS lost_image, l.status AS lost_status,
                    lu.full_name AS lost_reporter_name,
                    f.user_id AS found_user_id, f.title AS found_title,
                    f.category AS found_category, f.description AS found_description,
                    f.location_name AS found_location, f.reported_date AS found_date,
                    f.image_path AS found_image, f.status AS found_status,
                    fu.full_name AS found_reporter_name
                FROM item_matches m
                JOIN items l ON m.lost_item_id = l.id
                JOIN users lu ON l.user_id = lu.id
                JOIN items f ON m.found_item_id = f.id
                JOIN users fu ON f.user_id = fu.id
                WHERE (l.user_id = %s OR f.user_id = %s)
                  AND l.user_id != f.user_id
                  AND m.status != 'dismissed'
                  AND l.status IN ('open', 'claim_requested', 'verified')
                  AND f.status IN ('open', 'claim_requested', 'verified')
                ORDER BY m.match_score DESC, m.updated_at DESC
                LIMIT %s
                """,
                (user_id, user_id, limit),
            )
            rows = cursor.fetchall()
        finally:
            cursor.close()

        results = []
        for row in rows:
            results.append(cls._enrich_match_row(row, current_user_id=user_id))
        return results

    @classmethod
    def get_match_by_id(cls, match_id, current_user_id=None):
        """Return a single stored match with full lost & found item details."""
        cls.ensure_table_exists()
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT
                    m.*,
                    l.user_id AS lost_user_id, l.title AS lost_title,
                    l.category AS lost_category, l.description AS lost_description,
                    l.location_name AS lost_location, l.reported_date AS lost_date,
                    l.reported_time AS lost_time, l.image_path AS lost_image,
                    l.status AS lost_status, lu.full_name AS lost_reporter_name,
                    f.user_id AS found_user_id, f.title AS found_title,
                    f.category AS found_category, f.description AS found_description,
                    f.location_name AS found_location, f.reported_date AS found_date,
                    f.reported_time AS found_time, f.image_path AS found_image,
                    f.status AS found_status, fu.full_name AS found_reporter_name
                FROM item_matches m
                JOIN items l ON m.lost_item_id = l.id
                JOIN users lu ON l.user_id = lu.id
                JOIN items f ON m.found_item_id = f.id
                JOIN users fu ON f.user_id = fu.id
                WHERE m.id = %s
                LIMIT 1
                """,
                (match_id,),
            )
            row = cursor.fetchone()
        finally:
            cursor.close()

        if not row:
            return None
        return cls._enrich_match_row(row, current_user_id=current_user_id)

    @classmethod
    def get_or_create_match(cls, item_a, item_b):
        """Find or compute-and-store the match record between a lost item and a found item."""
        cls.ensure_table_exists()
        if item_a["item_type"] == item_b["item_type"]:
            return None
        lost_item, found_item = (
            (item_a, item_b) if item_a["item_type"] == "lost" else (item_b, item_a)
        )

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id FROM item_matches WHERE lost_item_id = %s AND found_item_id = %s LIMIT 1",
                (lost_item["id"], found_item["id"]),
            )
            existing = cursor.fetchone()
        finally:
            cursor.close()

        if existing:
            return existing["id"]

        metrics = MatchingEngine.compare_items(lost_item, found_item)
        stored = cls.upsert_match(lost_item["id"], found_item["id"], metrics)
        return stored["id"] if stored else None

    @staticmethod
    def update_status(match_id, status):
        """Update the status of a match ('pending', 'viewed', 'claimed', 'dismissed')."""
        if status not in ("pending", "viewed", "claimed", "dismissed"):
            raise ValueError(f"Invalid match status: {status}")
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "UPDATE item_matches SET status = %s WHERE id = %s",
                (status, match_id),
            )
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def _enrich_match_row(row, current_user_id=None):
        """Attach confidence label, parsed reasons, and perspective metadata to a match row."""
        row["reasons"] = _parse_reasons(row.get("match_reasons"))
        row["confidence_label"] = MatchingEngine.classify_confidence(row["match_score"])
        row["is_strong"] = row["match_score"] >= MatchingEngine.STRONG_MATCH_THRESHOLD

        lost_obj = {
            "id": row["lost_item_id"],
            "user_id": row["lost_user_id"],
            "title": row["lost_title"],
            "category": row["lost_category"],
            "description": row["lost_description"],
            "location_name": row["lost_location"],
            "reported_date": row["lost_date"],
            "reported_time": row.get("lost_time"),
            "image_path": row["lost_image"],
            "status": row["lost_status"],
            "reporter_name": row["lost_reporter_name"],
            "item_type": "lost",
        }
        found_obj = {
            "id": row["found_item_id"],
            "user_id": row["found_user_id"],
            "title": row["found_title"],
            "category": row["found_category"],
            "description": row["found_description"],
            "location_name": row["found_location"],
            "reported_date": row["found_date"],
            "reported_time": row.get("found_time"),
            "image_path": row["found_image"],
            "status": row["found_status"],
            "reporter_name": row["found_reporter_name"],
            "item_type": "found",
        }
        row["lost_item"] = lost_obj
        row["found_item"] = found_obj

        if current_user_id is not None and row["found_user_id"] == current_user_id:
            row["my_item"] = found_obj
            row["matched_item"] = lost_obj
            row["claim_target_item"] = lost_obj
        else:
            row["my_item"] = lost_obj
            row["matched_item"] = found_obj
            row["claim_target_item"] = found_obj

        return row
