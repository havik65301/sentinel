import unittest
from unittest.mock import patch

from sqlalchemy.exc import IntegrityError

from sentinel import create_app
from sentinel.extensions import db
from sentinel.models import User


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.mimetype, "application/json")
        body = response.get_json()
        self.assertEqual(set(body), {"error"})
        self.assertEqual(set(body["error"]), {"code", "message"})
        self.assertEqual(body["error"]["code"], code)
        self.assertTrue(body["error"]["message"])

    def test_invalid_bodies_and_fields(self):
        bodies = [
            None, [], "text", 42, True, {},
            {"email": "user@example.com"},
            {"password": "secret"},
            {"email": None, "password": "secret"},
            {"email": 123, "password": "secret"},
            {"email": "   ", "password": "secret"},
            {"email": "x" * 255, "password": "secret"},
            {"email": "user@example.com", "password": None},
            {"email": "user@example.com", "password": 123},
            {"email": "user@example.com", "password": ""},
        ]
        for body in bodies:
            with self.subTest(body=body):
                response = self.client.post("/api/register", json=body)
                self.assert_error(response, 400, "VALIDATION_ERROR")
        for body, content_type in [
            ("{", "application/json"),
            ('{"email":"user@example.com","password":"secret"}', "text/plain"),
        ]:
            response = self.client.post(
                "/api/register", data=body, content_type=content_type
            )
            self.assert_error(response, 400, "VALIDATION_ERROR")
        self.assertEqual(db.session.query(User).count(), 0)

    def test_creates_user_and_preserves_password(self):
        password = "  secret password  "
        response = self.client.post(
            "/api/register", json={"email": "  USER@Example.COM  ", "password": password}
        )
        self.assertEqual(response.status_code, 201)
        user = db.session.execute(db.select(User)).scalar_one()
        self.assertEqual(response.get_json(), {"id": user.id, "email": "user@example.com"})
        self.assertNotEqual(user.password_hash, password)
        self.assertTrue(user.check_password(password))
        self.assertFalse(user.check_password(password.strip()))
        self.assertFalse(user.check_password("not-the-password"))
        self.assertIsNotNone(user.created_at)
        self.assertEqual(user.role, "user")

    def test_accepts_maximum_email_length_and_whitespace_password(self):
        email = "x" * 254
        response = self.client.post(
            "/api/register", json={"email": f" {email} ", "password": " "}
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["email"], email)

    def test_duplicate_email_ignores_case_and_whitespace(self):
        body = {"email": "user@example.com", "password": "secret"}
        self.assertEqual(self.client.post("/api/register", json=body).status_code, 201)
        for email in (" user@example.com ", "USER@EXAMPLE.COM", " User@Example.Com "):
            with self.subTest(email=email):
                body["email"] = email
                self.assert_error(
                    self.client.post("/api/register", json=body), 409, "EMAIL_ALREADY_EXISTS"
                )
        self.assertEqual(db.session.query(User).count(), 1)

    def test_unrelated_integrity_failure_rolls_back(self):
        with patch.object(
            db.session, "commit", side_effect=IntegrityError("insert", {}, Exception())
        ):
            with self.assertRaises(IntegrityError):
                self.client.post(
                    "/api/register", json={"email": "user@example.com", "password": "secret"}
                )
        self.assertEqual(db.session.query(User).count(), 0)


if __name__ == "__main__":
    unittest.main()
