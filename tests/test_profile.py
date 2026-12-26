import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
from sqlalchemy.exc import IntegrityError

from sentinel import create_app
from sentinel.extensions import db
from sentinel.models import User


class ProfileUpdateTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.app.config["JWT_SECRET"] = "test-only-profile-secret-at-least-32-characters"
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        db.session.add_all([
            User(id=42, email="caller@example.com", password_hash="private-hash"),
            User(id=43, email="other@example.com", password_hash="other-private-hash"),
        ])
        db.session.commit()
        self.created_at = db.session.get(User, 42).created_at.isoformat()
        token = jwt.encode({
            "sub": "42", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)
        }, self.app.config["JWT_SECRET"], algorithm="HS256")
        self.headers = {"Authorization": f"Bearer {token}"}
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()

    def update(self, body, path="/api/me"):
        return self.client.patch(path, json=body, headers=self.headers)

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.mimetype, "application/json")
        self.assertEqual(set(response.get_json()), {"error"})
        self.assertEqual(response.get_json()["error"]["code"], code)
        self.assertTrue(response.get_json()["error"]["message"])

    def test_updates_only_callers_email_and_returns_safe_profile(self):
        response = self.update({"email": " New@Example.COM "}, "/api/me?id=43")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "id": 42, "email": "new@example.com", "created_at": self.created_at
        })
        db.session.remove()
        user = db.session.get(User, 42)
        self.assertEqual(user.email, "new@example.com")
        self.assertEqual(user.password_hash, "private-hash")
        self.assertEqual(user.created_at.isoformat(), self.created_at)
        self.assertEqual(db.session.get(User, 43).email, "other@example.com")
        self.assertEqual(
            self.client.get("/api/me", headers=self.headers).get_json(), response.get_json()
        )

    def test_current_email_is_allowed(self):
        self.assertEqual(self.update({"email": " CALLER@EXAMPLE.COM "}).status_code, 200)

    def test_email_length_boundary(self):
        response = self.update({"email": " " + "X" * 254 + " "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["email"], "x" * 254)

    def test_duplicate_email_returns_409_without_changing_profile(self):
        self.assert_error(
            self.update({"email": " OTHER@EXAMPLE.COM "}), 409, "EMAIL_ALREADY_EXISTS"
        )
        self.assertEqual(db.session.get(User, 42).email, "caller@example.com")

    def test_missing_user_returns_404(self):
        db.session.delete(db.session.get(User, 42))
        db.session.commit()
        response = self.update({"email": "new@example.com"})
        self.assert_error(response, 404, "USER_NOT_FOUND")
        self.assertEqual(response.get_json()["error"]["message"], "User not found")

    def test_invalid_bodies_and_email(self):
        for body in (
            None, [], "text", 42, True, {}, {"email": None}, {"email": 42},
            {"email": ""}, {"email": "   "}, {"email": "x" * 255},
        ):
            with self.subTest(body=body):
                self.assert_error(self.update(body), 400, "VALIDATION_ERROR")
        for data, content_type in (("{", "application/json"), ('{}', "text/plain")):
            self.assert_error(self.client.patch(
                "/api/me", data=data, content_type=content_type, headers=self.headers
            ), 400, "VALIDATION_ERROR")
        self.assertEqual(db.session.get(User, 42).email, "caller@example.com")

    def test_rejects_every_unapproved_field_without_partial_update(self):
        for field in ("id", "user_id", "role", "password_hash", "created_at", "display_name"):
            with self.subTest(field=field):
                response = self.update({"email": "new@example.com", field: "changed"})
                self.assert_error(response, 400, "VALIDATION_ERROR")
        self.assertEqual(db.session.get(User, 42).email, "caller@example.com")

    def test_requires_authentication(self):
        self.assert_error(
            self.client.patch("/api/me", json={"email": "new@example.com"}),
            401, "UNAUTHORIZED",
        )
        self.assertEqual(db.session.get(User, 42).email, "caller@example.com")

    def test_unrelated_integrity_failure_rolls_back(self):
        with patch.object(
            db.session, "commit", side_effect=IntegrityError("update", {}, Exception())
        ):
            with self.assertRaises(IntegrityError):
                self.update({"email": "new@example.com"})
        self.assertEqual(db.session.get(User, 42).email, "caller@example.com")


if __name__ == "__main__":
    unittest.main()
