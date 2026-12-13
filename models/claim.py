from database.db import get_db_connection


class ClaimModel:
    """Data access layer for item ownership claims and recovery."""

    @staticmethod
    def create_claim(item_id, claimant_id, identifying_details):
        """Create a new claim and update the item status to claim_requested."""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO claims (item_id, claimant_id, identifying_details, status)
                VALUES (%s, %s, %s, 'pending')
                """,
                (item_id, claimant_id, identifying_details.strip()),
            )
            claim_id = cursor.lastrowid
            cursor.execute(
                "UPDATE items SET status = 'claim_requested' WHERE id = %s AND status = 'open'",
                (item_id,),
            )
            conn.commit()
            return claim_id
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def has_active_claim(item_id, claimant_id):
        """Return True if claimant_id already has a pending, verified, or returned claim on item_id."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                """
                SELECT id FROM claims
                WHERE item_id = %s AND claimant_id = %s
                  AND status IN ('pending', 'verified', 'returned')
                LIMIT 1
                """,
                (item_id, claimant_id),
            )
            return cursor.fetchone() is not None
        finally:
            cursor.close()

    @staticmethod
    def get_claim_by_id(claim_id):
        """Return a single claim joined with item owner info."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT c.*, i.title AS item_title, i.user_id AS item_owner_id
                FROM claims c
                JOIN items i ON c.item_id = i.id
                WHERE c.id = %s
                LIMIT 1
            """
            cursor.execute(query, (claim_id,))
            return cursor.fetchone()
        finally:
            cursor.close()

    @staticmethod
    def get_claims_for_item(item_id):
        """Return all claims for a specific item."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT c.*, u.full_name AS claimant_name, u.usn AS claimant_usn
                FROM claims c
                JOIN users u ON c.claimant_id = u.id
                WHERE c.item_id = %s
                ORDER BY c.created_at DESC
            """
            cursor.execute(query, (item_id,))
            return cursor.fetchall()
        finally:
            cursor.close()

    @staticmethod
    def get_all_claims():
        """Return all claims across the platform for admin review."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT c.*, i.title AS item_title, i.item_type, i.location_name,
                       u.full_name AS claimant_name, u.usn AS claimant_usn
                FROM claims c
                JOIN items i ON c.item_id = i.id
                JOIN users u ON c.claimant_id = u.id
                ORDER BY c.created_at DESC
            """
            cursor.execute(query)
            return cursor.fetchall()
        finally:
            cursor.close()

    @staticmethod
    def verify_claim(claim_id, admin_id, verification_notes=""):
        """Admin verifies ownership of a claim."""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                UPDATE claims
                SET status = 'verified', verified_by = %s, verification_notes = %s
                WHERE id = %s
                """,
                (admin_id, verification_notes.strip(), claim_id),
            )
            cursor.execute(
                """
                UPDATE items i
                JOIN claims c ON c.item_id = i.id
                SET i.status = 'verified'
                WHERE c.id = %s
                """,
                (claim_id,),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def mark_returned(claim_id, verification_notes=""):
        """Mark claim and item as returned with recovery date."""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                UPDATE claims
                SET status = 'returned',
                    recovery_date = NOW(),
                    verification_notes = COALESCE(NULLIF(%s, ''), verification_notes)
                WHERE id = %s
                """,
                (verification_notes.strip(), claim_id),
            )
            cursor.execute(
                """
                UPDATE items i
                JOIN claims c ON c.item_id = i.id
                SET i.status = 'returned'
                WHERE c.id = %s
                """,
                (claim_id,),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def reject_claim(claim_id, verification_notes=""):
        """Reject a claim and reopen the item if no other pending claims remain."""
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT item_id FROM claims WHERE id = %s LIMIT 1",
                (claim_id,),
            )
            claim_row = cursor.fetchone()
            cursor.execute(
                """
                UPDATE claims
                SET status = 'rejected', verification_notes = %s
                WHERE id = %s
                """,
                (verification_notes.strip(), claim_id),
            )
            if claim_row:
                item_id = claim_row["item_id"]
                cursor.execute(
                    "SELECT COUNT(*) AS cnt FROM claims WHERE item_id = %s AND status = 'pending'",
                    (item_id,),
                )
                pending_count = (cursor.fetchone() or {"cnt": 0})["cnt"]
                if pending_count == 0:
                    cursor.execute(
                        "UPDATE items SET status = 'open' WHERE id = %s AND status = 'claim_requested'",
                        (item_id,),
                    )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
