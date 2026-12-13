from database.db import get_db_connection
from models.matching_engine import MatchingEngine


class ItemModel:
    """Data access layer for lost and found items."""

    @staticmethod
    def create_item(
        user_id,
        title,
        category,
        description,
        item_type,
        location_name,
        latitude,
        longitude,
        image_path,
        reported_date,
        reported_time,
        contact_details,
    ):
        """Insert a new lost or found item into MySQL and return its ID."""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            query = """
                INSERT INTO items (
                    user_id, title, category, description, item_type,
                    status, location_name, latitude, longitude,
                    image_path, reported_date, reported_time, contact_details
                )
                VALUES (%s, %s, %s, %s, %s, 'open', %s, %s, %s, %s, %s, %s, %s)
            """
            cursor.execute(
                query,
                (
                    user_id,
                    title.strip(),
                    category.strip(),
                    description.strip(),
                    item_type,
                    location_name.strip(),
                    latitude,
                    longitude,
                    image_path,
                    reported_date,
                    reported_time or None,
                    contact_details.strip(),
                ),
            )
            conn.commit()
            return cursor.lastrowid
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def get_dashboard_stats():
        """Return real counts of lost, found, and recovered items from MySQL."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT
                    COALESCE(SUM(CASE WHEN item_type = 'lost' THEN 1 ELSE 0 END), 0) AS total_lost,
                    COALESCE(SUM(CASE WHEN item_type = 'found' THEN 1 ELSE 0 END), 0) AS total_found,
                    COALESCE(SUM(CASE WHEN status IN ('returned', 'recovered') THEN 1 ELSE 0 END), 0) AS total_recovered
                FROM items
            """
            cursor.execute(query)
            row = cursor.fetchone()
            return row or {"total_lost": 0, "total_found": 0, "total_recovered": 0}
        finally:
            cursor.close()

    @staticmethod
    def get_recent_reports(limit=5):
        """Return the most recent lost/found item reports."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT
                    i.id, i.title, i.category, i.item_type, i.status,
                    i.location_name, i.reported_date, i.created_at,
                    u.full_name AS reporter_name
                FROM items i
                JOIN users u ON i.user_id = u.id
                ORDER BY i.created_at DESC
                LIMIT %s
            """
            cursor.execute(query, (limit,))
            return cursor.fetchall()
        finally:
            cursor.close()

    @staticmethod
    def get_items_by_user(user_id):
        """Return all reports belonging to a specific student."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT *
                FROM items
                WHERE user_id = %s
                ORDER BY created_at DESC
            """
            cursor.execute(query, (user_id,))
            return cursor.fetchall()
        finally:
            cursor.close()

    @staticmethod
    def get_items(
        item_type=None,
        search_query=None,
        category=None,
        location=None,
        reported_date=None,
    ):
        """Return items filtered by type, name/text, category, location, and date."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            conditions = []
            params = []
            if item_type in ("lost", "found"):
                conditions.append("i.item_type = %s")
                params.append(item_type)
            if search_query:
                conditions.append("(i.title LIKE %s OR i.description LIKE %s)")
                like = f"%{search_query.strip()}%"
                params.extend([like, like])
            if category:
                conditions.append("i.category = %s")
                params.append(category.strip())
            if location:
                conditions.append("i.location_name LIKE %s")
                params.append(f"%{location.strip()}%")
            if reported_date:
                conditions.append("i.reported_date = %s")
                params.append(reported_date.strip())

            where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            query = f"""
                SELECT i.*, u.full_name AS reporter_name
                FROM items i
                JOIN users u ON i.user_id = u.id
                {where_clause}
                ORDER BY i.created_at DESC
            """
            cursor.execute(query, tuple(params))
            return cursor.fetchall()
        finally:
            cursor.close()

    @staticmethod
    def get_item_by_id(item_id):
        """Return a single item joined with reporter name."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT i.*, u.full_name AS reporter_name
                FROM items i
                JOIN users u ON i.user_id = u.id
                WHERE i.id = %s
                LIMIT 1
            """
            cursor.execute(query, (item_id,))
            return cursor.fetchone()
        finally:
            cursor.close()

    @staticmethod
    def find_matches(item, min_score=None, limit=5):
        """Compare item against opposite-type active items in MySQL using the AI matching engine."""
        if min_score is None:
            min_score = MatchingEngine.MIN_MATCH_SCORE
        opposite_type = "found" if item["item_type"] == "lost" else "lost"
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT i.*, u.full_name AS reporter_name
                FROM items i
                JOIN users u ON i.user_id = u.id
                WHERE i.item_type = %s
                  AND i.id != %s
                  AND i.status IN ('open', 'claim_requested', 'verified')
                ORDER BY i.created_at DESC
            """
            cursor.execute(query, (opposite_type, item["id"]))
            candidates = cursor.fetchall()
        finally:
            cursor.close()

        matches = []
        for cand in candidates:
            metrics = MatchingEngine.compare_items(item, cand)
            if metrics["match_score"] >= min_score:
                cand.update(metrics)
                matches.append(cand)

        matches.sort(key=lambda x: x["match_score"], reverse=True)
        return matches[:limit]

    @staticmethod
    def create_contact_request(item_id, sender_id, receiver_id, message):
        """Store a secure contact request in MySQL."""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO contact_requests (item_id, sender_id, receiver_id, message)
                VALUES (%s, %s, %s, %s)
                """,
                (item_id, sender_id, receiver_id, message.strip()),
            )
            conn.commit()
            return cursor.lastrowid
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def get_map_markers():
        """Return all active items with valid coordinates for the campus map."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT i.id, i.title, i.description, i.category, i.item_type, i.status,
                       i.location_name, i.latitude, i.longitude, i.image_path, i.reported_date
                FROM items i
                WHERE i.latitude IS NOT NULL
                  AND i.longitude IS NOT NULL
                  AND i.status IN ('open', 'claim_requested', 'verified')
                ORDER BY i.created_at DESC
            """
            cursor.execute(query)
            return cursor.fetchall()
        finally:
            cursor.close()

    @staticmethod
    def mark_recovered(item_id, user_id):
        """Mark an item as recovered only if owned by user_id."""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "UPDATE items SET status = 'recovered' WHERE id = %s AND user_id = %s",
                (item_id, user_id),
            )
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def delete_user_item(item_id, user_id):
        """Delete an item only if owned by user_id."""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "DELETE FROM items WHERE id = %s AND user_id = %s",
                (item_id, user_id),
            )
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
