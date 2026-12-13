import unittest
from unittest.mock import MagicMock, patch

try:
    from tests.stub_deps import ensure_test_dependencies
except ImportError:
    from stub_deps import ensure_test_dependencies

ensure_test_dependencies()

from app import create_app
from models.match import MatchModel


def _sample_match(
    match_id=12,
    lost_user_id=1,
    found_user_id=2,
    score=84,
    status="pending",
):
    lost_obj = {
        "id": 101,
        "user_id": lost_user_id,
        "title": "Brown Leather Wallet",
        "category": "Wallet",
        "description": "Brown leather wallet with college library slip inside",
        "location_name": "Central Library",
        "reported_date": "2026-12-10",
        "reported_time": None,
        "image_path": None,
        "status": "open",
        "reporter_name": "Asha Rao",
        "item_type": "lost",
    }
    found_obj = {
        "id": 202,
        "user_id": found_user_id,
        "title": "Leather Wallet Brown",
        "category": "Wallet",
        "description": "Found brown wallet near central library desk",
        "location_name": "Central Library Desk",
        "reported_date": "2026-12-11",
        "reported_time": None,
        "image_path": None,
        "status": "open",
        "reporter_name": "Rohan Kumar",
        "item_type": "found",
    }
    return {
        "id": match_id,
        "lost_item_id": 101,
        "found_item_id": 202,
        "match_score": score,
        "name_score": 88,
        "description_score": 72,
        "category_score": 100,
        "location_score": 80,
        "reasons": [
            "High item name similarity (88%)",
            "Exact category match (Wallet)",
            "Close campus location (Central Library / Central Library Desk)",
        ],
        "confidence_label": "Strong Match",
        "is_strong": score >= 65,
        "status": status,
        "lost_user_id": lost_user_id,
        "found_user_id": found_user_id,
        "lost_item": lost_obj,
        "found_item": found_obj,
        "my_item": lost_obj,
        "matched_item": found_obj,
        "claim_target_item": found_obj,
    }


class TestMatchingRoutesAndPersistence(unittest.TestCase):
    """Integration tests for dashboard matching UI, match details, notifications, and claims."""

    def setUp(self):
        self.app = create_app("development")
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.client.session_transaction() as sess:
            sess["user_id"] = 1
            sess["user_name"] = "Asha Rao"
            sess["user_usn"] = "1MS23CS001"
            sess["user_role"] = "student"

    @patch("routes.main.NotificationModel.get_unread_count", return_value=1)
    @patch("routes.main.NotificationModel.get_latest_for_user", return_value=[])
    @patch("routes.main.MatchModel.get_matches_for_user")
    @patch("routes.main.MatchModel.sync_matches_for_user")
    @patch("routes.main.ItemModel.get_recent_reports", return_value=[])
    @patch(
        "routes.main.ItemModel.get_dashboard_stats",
        return_value={"total_lost": 3, "total_found": 2, "total_recovered": 1},
    )
    def test_dashboard_displays_possible_matches_and_view_button(
        self,
        _mock_stats,
        _mock_recent,
        mock_sync,
        mock_get_matches,
        _mock_notes,
        _mock_unread,
    ):
        mock_get_matches.return_value = [_sample_match(match_id=12, score=84)]

        resp = self.client.get("/dashboard")
        html = resp.get_data(as_text=True)

        self.assertEqual(resp.status_code, 200)
        mock_sync.assert_called_once_with(1)
        self.assertIn("AI-Powered Possible Matches", html)
        self.assertIn("84% Match", html)
        self.assertIn("Leather Wallet Brown", html)
        self.assertIn("View Match Details", html)
        self.assertIn("/matches/12", html)

    @patch("routes.main.NotificationModel.get_unread_count", return_value=0)
    @patch("routes.main.ClaimModel.has_active_claim", return_value=False)
    @patch("routes.main.MatchModel.update_status")
    @patch("routes.main.MatchModel.get_match_by_id")
    def test_match_detail_renders_breakdown_and_claim_form(
        self, mock_get_match, mock_update_status, _mock_has_claim, _mock_unread
    ):
        mock_get_match.return_value = _sample_match(match_id=12, status="pending")

        resp = self.client.get("/matches/12")
        html = resp.get_data(as_text=True)

        self.assertEqual(resp.status_code, 200)
        mock_update_status.assert_called_once_with(12, "viewed")
        self.assertIn("AI-Powered Match Analysis", html)
        self.assertIn("84%", html)
        self.assertIn("88%", html)
        self.assertIn("Submit Secure Claim Request", html)
        self.assertIn("/matches/12/claim", html)

    @patch("routes.main.NotificationModel.get_unread_count", return_value=0)
    @patch("routes.main.NotificationModel.create_notification")
    @patch("routes.main.MatchModel.update_status")
    @patch("routes.main.ClaimModel.create_claim", return_value=55)
    @patch("routes.main.ClaimModel.has_active_claim", return_value=False)
    @patch("routes.main.MatchModel.get_match_by_id")
    def test_submit_secure_claim_from_match_detail(
        self,
        mock_get_match,
        _mock_has_claim,
        mock_create_claim,
        mock_update_status,
        mock_notify,
        _mock_unread,
    ):
        mock_get_match.return_value = _sample_match(match_id=12, lost_user_id=1, found_user_id=2)

        resp = self.client.post(
            "/matches/12/claim",
            data={"identifying_details": "Has my college library card and silver zipper pocket inside."},
            follow_redirects=False,
        )

        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp.location.endswith("/matches/12"))
        mock_create_claim.assert_called_once_with(
            202,
            1,
            "Has my college library card and silver zipper pocket inside.",
        )
        mock_update_status.assert_called_once_with(12, "claimed")
        mock_notify.assert_called_once()
        self.assertEqual(mock_notify.call_args[0][0], 2)

    @patch("routes.main.NotificationModel.get_unread_count", return_value=0)
    @patch("routes.main.ClaimModel.create_claim")
    @patch("routes.main.MatchModel.get_match_by_id")
    def test_claim_rejects_short_identifying_details(
        self, mock_get_match, mock_create_claim, _mock_unread
    ):
        mock_get_match.return_value = _sample_match(match_id=12)

        resp = self.client.post(
            "/matches/12/claim",
            data={"identifying_details": "mine"},
            follow_redirects=False,
        )

        self.assertEqual(resp.status_code, 302)
        mock_create_claim.assert_not_called()

    @patch("routes.main.NotificationModel.get_unread_count", return_value=0)
    @patch("routes.main.MatchModel.update_status")
    @patch("routes.main.MatchModel.get_match_by_id")
    def test_dismiss_match_only_allowed_for_participant(
        self, mock_get_match, mock_update_status, _mock_unread
    ):
        mock_get_match.return_value = _sample_match(match_id=12, lost_user_id=1, found_user_id=2)
        resp = self.client.post("/matches/12/dismiss", follow_redirects=False)
        self.assertEqual(resp.status_code, 302)
        mock_update_status.assert_called_once_with(12, "dismissed")

        mock_update_status.reset_mock()
        mock_get_match.return_value = _sample_match(match_id=13, lost_user_id=8, found_user_id=9)
        resp_unauth = self.client.post("/matches/13/dismiss", follow_redirects=False)
        self.assertEqual(resp_unauth.status_code, 302)
        mock_update_status.assert_not_called()

    @patch("routes.main.NotificationModel.get_unread_count", return_value=0)
    @patch("routes.main.MatchModel.sync_matches_for_item")
    @patch("routes.main.ItemModel.get_item_by_id")
    @patch("routes.main.NotificationModel.create_notification")
    @patch("routes.main.ItemModel.create_item", return_value=99)
    def test_report_lost_triggers_match_sync_and_notifications(
        self,
        _mock_create,
        _mock_notify,
        mock_get_item,
        mock_sync,
        _mock_unread,
    ):
        lost_record = {
            "id": 99,
            "user_id": 1,
            "title": "Black Dell Laptop",
            "category": "Laptop",
            "description": "Black Dell laptop with silver sticker",
            "item_type": "lost",
            "location_name": "Central Library",
        }
        mock_get_item.return_value = lost_record
        mock_sync.return_value = [{"id": 5, "match_score": 82}]

        resp = self.client.post(
            "/report-lost",
            data={
                "title": "Black Dell Laptop",
                "category": "Laptop",
                "description": "Black Dell laptop with silver sticker",
                "reported_date": "2026-12-13",
                "location_name": "Central Library",
                "contact_details": "asha@college.edu",
            },
            follow_redirects=False,
        )

        self.assertEqual(resp.status_code, 302)
        mock_sync.assert_called_once_with(lost_record, notify_strong=True)

    @patch("routes.main.NotificationModel.get_unread_count", return_value=0)
    @patch("routes.main.MatchModel.sync_matches_for_item")
    @patch("routes.main.ItemModel.get_item_by_id")
    @patch("routes.main.NotificationModel.create_notification")
    @patch("routes.main.ItemModel.create_item", return_value=105)
    def test_report_found_triggers_match_sync_and_notifications(
        self,
        _mock_create,
        _mock_notify,
        mock_get_item,
        mock_sync,
        _mock_unread,
    ):
        found_record = {
            "id": 105,
            "user_id": 1,
            "title": "Brown Leather Wallet",
            "category": "Wallet",
            "description": "Found brown leather wallet near library",
            "item_type": "found",
            "location_name": "Central Library",
        }
        mock_get_item.return_value = found_record
        mock_sync.return_value = [{"id": 9, "match_score": 88}]

        resp = self.client.post(
            "/report-found",
            data={
                "title": "Brown Leather Wallet",
                "category": "Wallet",
                "description": "Found brown leather wallet near library",
                "reported_date": "2026-12-13",
                "location_name": "Central Library",
                "contact_details": "asha@college.edu",
            },
            follow_redirects=False,
        )

        self.assertEqual(resp.status_code, 302)
        mock_sync.assert_called_once_with(found_record, notify_strong=True)

    @patch("routes.main.NotificationModel.get_unread_count", return_value=0)
    @patch("routes.main.MatchModel.get_or_create_match", return_value=77)
    @patch("routes.main.ItemModel.find_matches")
    @patch("routes.main.ItemModel.get_item_by_id")
    def test_item_detail_displays_view_match_details_button(
        self,
        mock_get_item,
        mock_find_matches,
        _mock_get_or_create,
        _mock_unread,
    ):
        mock_get_item.return_value = {
            "id": 101,
            "user_id": 1,
            "title": "Brown Leather Wallet",
            "category": "Wallet",
            "description": "Brown leather wallet",
            "item_type": "lost",
            "status": "open",
            "location_name": "Central Library",
            "reported_date": "2026-12-10",
            "reported_time": None,
            "image_path": None,
            "reporter_name": "Asha Rao",
        }
        mock_find_matches.return_value = [
            {
                "id": 202,
                "user_id": 2,
                "title": "Leather Wallet Brown",
                "category": "Wallet",
                "item_type": "found",
                "location_name": "Central Library Desk",
                "match_score": 84,
                "name_score": 88,
                "description_score": 72,
                "location_score": 80,
                "is_strong": True,
            }
        ]

        resp = self.client.get("/items/101")
        html = resp.get_data(as_text=True)

        self.assertEqual(resp.status_code, 200)
        self.assertIn("View Match Details", html)
        self.assertIn("/matches/77", html)

    @patch("routes.main.NotificationModel.get_unread_count", return_value=0)
    @patch("routes.main.ClaimModel.create_claim")
    @patch("routes.main.ClaimModel.has_active_claim", return_value=True)
    @patch("routes.main.MatchModel.get_match_by_id")
    def test_claim_prevents_duplicate_active_claim(
        self, mock_get_match, _mock_has_claim, mock_create_claim, _mock_unread
    ):
        mock_get_match.return_value = _sample_match(match_id=12, lost_user_id=1, found_user_id=2)

        resp = self.client.post(
            "/matches/12/claim",
            data={"identifying_details": "Brown wallet with library receipt inside."},
            follow_redirects=False,
        )

        self.assertEqual(resp.status_code, 302)
        mock_create_claim.assert_not_called()

    @patch("routes.main.NotificationModel.get_unread_count", return_value=0)
    @patch("routes.main.ClaimModel.has_active_claim", return_value=True)
    @patch("routes.main.MatchModel.get_match_by_id")
    def test_match_detail_shows_already_claimed_banner(
        self, mock_get_match, _mock_has_claim, _mock_unread
    ):
        mock_get_match.return_value = _sample_match(
            match_id=12, lost_user_id=1, found_user_id=2, status="claimed"
        )

        resp = self.client.get("/matches/12")
        html = resp.get_data(as_text=True)

        self.assertEqual(resp.status_code, 200)
        self.assertIn("Claim Request Submitted!", html)

    @patch("models.match.NotificationModel.create_notification")
    @patch("models.match.MatchModel._mark_notified")
    @patch("models.match.MatchModel.upsert_match")
    @patch("models.match.MatchModel.ensure_table_exists")
    @patch("models.match.get_db_connection")
    def test_sync_matches_notifies_strong_matches_once(
        self,
        mock_get_conn,
        _mock_ensure,
        mock_upsert,
        mock_mark_notified,
        mock_notify,
    ):
        found_candidate = {
            "id": 202,
            "user_id": 2,
            "title": "Black Dell Inspiron Laptop",
            "category": "Laptop",
            "description": "Black Dell Inspiron laptop with silver sticker",
            "item_type": "found",
            "location_name": "Central Library 2nd Floor",
            "latitude": None,
            "longitude": None,
            "reporter_name": "Rohan Kumar",
        }
        lost_item = {
            "id": 101,
            "user_id": 1,
            "title": "Black Dell Inspiron Laptop",
            "category": "Laptop",
            "description": "Black Dell Inspiron laptop with silver sticker",
            "item_type": "lost",
            "location_name": "Central Library 2nd Floor",
            "latitude": None,
            "longitude": None,
        }

        cursor = MagicMock()
        cursor.fetchall.return_value = [found_candidate]
        conn = MagicMock()
        conn.cursor.return_value = cursor
        mock_get_conn.return_value = conn

        mock_upsert.return_value = {
            "id": 42,
            "lost_item_id": 101,
            "found_item_id": 202,
            "match_score": 95,
            "notified_lost_owner": False,
            "notified_found_owner": True,
        }

        matches = MatchModel.sync_matches_for_item(lost_item, notify_strong=True)

        self.assertEqual(len(matches), 1)
        mock_upsert.assert_called_once()
        mock_notify.assert_called_once()
        self.assertEqual(mock_notify.call_args[0][0], 1)
        mock_mark_notified.assert_called_once_with(42, lost_owner=True, found_owner=False)


if __name__ == "__main__":
    unittest.main()
