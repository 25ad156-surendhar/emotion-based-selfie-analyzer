"""
Automated unit & Flask route verification suite (no fake model metrics).

Run locally after installing Python & requirements.txt:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import unittest

from unittest.mock import patch

from backend import create_app
from backend.services.assistant_service import answer_with_context, answer_with_meta
from backend.services.image_service import InvalidImageError, _read_and_validate_bytes
from backend.utils.validators import (
    validate_email,
    validate_password,
    validate_registration_form,
    validate_username,
)
from ml.class_imbalance import compute_balanced_class_weights


class ValidatorTests(unittest.TestCase):
    def test_valid_registration_passes(self):
        errors = validate_registration_form(
            full_name="Aarav Sharma",
            email="aarav@example.com",
            username="aarav_ml",
            password="Strong!Password1",
            confirm_password="Strong!Password1",
        )
        self.assertEqual(errors, {})

    def test_invalid_registration_caught(self):
        errors = validate_registration_form(
            full_name="A",
            email="not-an-email",
            username="ab",
            password="weak",
            confirm_password="different",
        )
        self.assertIn("full_name", errors)
        self.assertIn("email", errors)
        self.assertIn("username", errors)
        self.assertIn("password", errors)
        self.assertIn("confirm_password", errors)

    def test_email_and_username_edge_cases(self):
        self.assertIsNone(validate_email("User.Name+1@domain.org"))
        self.assertIsNotNone(validate_email("missing-at.com"))
        self.assertIsNone(validate_username("user_123"))
        self.assertIsNotNone(validate_username("bad username!"))
        self.assertEqual(validate_password("Strong@Pass9", "Strong@Pass9"), [])


class ImageValidationTests(unittest.TestCase):
    def test_rejects_empty_bytes(self):
        with self.assertRaises(InvalidImageError):
            _read_and_validate_bytes(b"", "test.jpg", 10 * 1024 * 1024)

    def test_rejects_unsupported_extension(self):
        with self.assertRaises(InvalidImageError):
            _read_and_validate_bytes(b"fake", "doc.pdf", 10 * 1024 * 1024)

    def test_rejects_corrupt_jpg(self):
        with self.assertRaises(InvalidImageError):
            _read_and_validate_bytes(b"not-a-real-jpeg", "selfie.jpg", 10 * 1024 * 1024)

    def test_rejects_oversized_file(self):
        with self.assertRaises(InvalidImageError):
            _read_and_validate_bytes(b"x" * 200, "selfie.png", 100)


class ClassImbalanceTests(unittest.TestCase):
    def test_disgust_gets_higher_weight_than_happy(self):
        counts = {
            "angry": 3000,
            "disgust": 370,
            "fear": 3200,
            "happy": 6000,
            "neutral": 4000,
            "sad": 4000,
            "surprise": 2500,
        }
        mapping = {name: i for i, name in enumerate(sorted(counts))}
        result = compute_balanced_class_weights(counts, mapping, strategy="balanced")
        weights = result["class_weights_by_name"]
        self.assertGreater(weights["disgust"], weights["happy"])
        self.assertEqual(result["computed_from_split"], "train_only")


class AssistantGuardrailTests(unittest.TestCase):
    def test_crisis_message_prioritizes_helplines(self):
        reply, _ = answer_with_context(1, "I want to hurt myself and can't go on.", {})
        self.assertIn("helpline", reply.lower())

    def test_safe_math_evaluation(self):
        reply, ctx, meta = answer_with_meta(1, "What is (25 * 4) + 10?", {})
        self.assertIn("110", reply)
        self.assertEqual(meta["emotion"], "doubt")
        self.assertEqual(ctx.get("last_topic"), "math")

        pct_reply, _, _ = answer_with_meta(1, "15% of 200", {})
        self.assertIn("30", pct_reply)

        div0_reply, _, _ = answer_with_meta(1, "10 / 0", {})
        self.assertIn("zero", div0_reply.lower())

    def test_builtin_doubt_helper_answers_ml_and_python(self):
        reply, ctx, meta = answer_with_meta(1, "What is a CNN?", {})
        self.assertIn("Convolutional Neural Network", reply)
        self.assertEqual(meta["emotion"], "doubt")
        self.assertEqual(ctx.get("last_topic"), "doubt")

    def test_open_ended_query_gives_honest_gemini_hint_when_unconfigured(self):
        with (
            patch("backend.services.assistant_service.is_gemini_configured", return_value=False),
            patch("backend.services.assistant_service.lookup_wikipedia_summary", return_value=None),
        ):
            reply, _, _ = answer_with_meta(1, "What is the capital of Japan?", {})
        self.assertIn("GEMINI_API_KEY", reply)
        self.assertNotIn("outside my scope", reply.lower())

    def test_wikipedia_lookup_answers_general_knowledge_without_key(self):
        with (
            patch("backend.services.assistant_service.is_gemini_configured", return_value=False),
            patch(
                "backend.services.assistant_service.lookup_wikipedia_summary",
                return_value=("**Tokyo**\nTokyo is the capital of Japan.", "https://en.wikipedia.org/wiki/Tokyo"),
            ),
        ):
            reply, ctx, meta = answer_with_meta(1, "What is the capital of Japan?", {})
        self.assertIn("Tokyo is the capital of Japan", reply)
        self.assertIn("wikipedia.org", reply)
        self.assertEqual(ctx.get("last_topic"), "knowledge")
        self.assertEqual(meta["emotion"], "doubt")

    def test_builtin_small_talk_time_joke_and_unit_conversion(self):
        reply_hi, _, _ = answer_with_meta(1, "How are you?", {})
        self.assertIn("doing great", reply_hi.lower())

        reply_joke, _, _ = answer_with_meta(1, "Tell me a joke", {})
        self.assertTrue(len(reply_joke) > 15)

        reply_date, _, _ = answer_with_meta(1, "What is today's date?", {})
        self.assertIn("Today is", reply_date)

        reply_conv, _, _ = answer_with_meta(1, "100 C to F", {})
        self.assertIn("212.00", reply_conv)

    def test_gemini_mode_answers_any_doubt_when_configured(self):
        with (
            patch("backend.services.assistant_service.is_gemini_configured", return_value=True),
            patch("backend.services.assistant_service.load_recent_chat_messages", return_value=[]),
            patch("backend.services.assistant_service.ask_gemini", return_value="Tokyo is the capital of Japan.") as mock_ask,
        ):
            reply, ctx, meta = answer_with_meta(1, "What is the capital of Japan?", {})
        mock_ask.assert_called_once()
        self.assertEqual(reply, "Tokyo is the capital of Japan.")
        self.assertEqual(meta["emotion"], "ai")
        self.assertEqual(ctx.get("last_topic"), "gemini_ai")

    def test_crisis_still_overrides_gemini_mode(self):
        with (
            patch("backend.services.assistant_service.is_gemini_configured", return_value=True),
            patch("backend.services.assistant_service.ask_gemini") as mock_ask,
        ):
            reply, _, meta = answer_with_meta(1, "I want to hurt myself.", {})
        mock_ask.assert_not_called()
        self.assertEqual(meta["emotion"], "crisis")
        self.assertIn("helpline", reply.lower())

    def test_explains_happy_vs_surprise_without_db(self):
        reply, ctx = answer_with_context(1, "What is the difference between Happy and Surprise?", {})
        self.assertIn("Happy", reply)
        self.assertIn("Surprise", reply)
        self.assertEqual(ctx.get("last_topic"), "comparison")

    def test_fear_exam_gives_actionable_support(self):
        reply, ctx = answer_with_context(
            1,
            "In a few minutes I have an exam, but I have not prepared. How do I handle my fear?",
            {},
        )
        self.assertIn("breath", reply.lower())
        self.assertEqual(ctx.get("last_emotion"), "fear")


class FlaskRouteSecurityTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_landing_page_loads(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Emotion-Based", resp.data)
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "SAMEORIGIN")

    def test_auth_pages_load(self):
        for path in ("/login", "/register", "/forgot-password"):
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_protected_routes_redirect_when_logged_out(self):
        for path in ("/dashboard", "/analyze", "/history", "/analytics", "/assistant", "/reports", "/profile"):
            resp = self.client.get(path, follow_redirects=False)
            self.assertEqual(resp.status_code, 302, f"{path} should redirect")
            self.assertIn("/login", resp.headers.get("Location", ""))

    def test_health_endpoint_reports_real_state(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("dataset", data)
        self.assertIn("model", data)

    def test_csrf_required_on_logout_and_register(self):
        self.assertEqual(self.client.post("/logout").status_code, 400)
        self.assertEqual(
            self.client.post(
                "/register",
                data={"full_name": "Test", "email": "t@e.com", "username": "testu", "password": "a", "confirm_password": "a"},
            ).status_code,
            400,
        )

    def test_404_page_renders_cleanly(self):
        resp = self.client.get("/does-not-exist")
        self.assertEqual(resp.status_code, 404)
        self.assertIn(b"Page Not Found", resp.data)


if __name__ == "__main__":
    unittest.main()
