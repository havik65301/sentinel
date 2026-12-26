import unittest
from datetime import datetime, timezone

import jwt

from sentinel import create_app
from sentinel.extensions import db


class LoginTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.app.config.update(
            JWT_SECRET="test-only-signing-secret-at-least-32-characters",
            JWT_ACCESS_TOKEN_LIFETIME_SECONDS=73,
        )
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()
        self.email = "User@example.com"
        self.password = "  example password  "
        response = self.client.post(
            "/api/register", json={"email": self.email, "password": self.password}
        )
        self.assertEqual(response.status_code, 201)
        self.user_id = response.get_json()["id"]

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()

    def test_success_with_matching_email_normalization(self):
        for email in (self.email.lower(), self.email.upper(), f" {self.email} "):
            with self.subTest(email=email):
                before = int(datetime.now(timezone.utc).timestamp())
                response = self.client.post(
                    "/api/login",
                    json={"email": email, "password": self.password},
                )
                self.assertEqual(response.status_code, 200)
                after = int(datetime.now(timezone.utc).timestamp())
                body = response.get_json()
                self.assertEqual(set(body), {"access_token"})
                self.assertIsInstance(body["access_token"], str)
                payload = jwt.decode(
                    body["access_token"], self.app.config["JWT_SECRET"],
                    algorithms=["HS256"], options={"require": ["sub", "role", "exp"]},
                )
                self.assertEqual(payload["sub"], str(self.user_id))
                self.assertEqual(payload["role"], "user")
                lifetime = self.app.config["JWT_ACCESS_TOKEN_LIFETIME_SECONDS"]
                self.assertGreaterEqual(payload["exp"], before + lifetime)
                self.assertLessEqual(payload["exp"], after + lifetime)

    def test_wrong_email_and_password_have_identical_errors(self):
        for email, password in [
            ("missing@example.com", self.password),
            (self.email, "not-the-password"),
            (self.email, self.password.strip()),
        ]:
            with self.subTest(email=email, password=password):
                response = self.client.post(
                    "/api/login", json={"email": email, "password": password}
                )
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.get_json(), {
                    "error": {
                        "code": "INVALID_CREDENTIALS",
                        "message": "Invalid email or password",
                    }
                })

    def test_invalid_bodies_and_fields(self):
        for body in [
            None, [], "text", 42, True, {},
            {"email": self.email},
            {"password": self.password},
            {"email": None, "password": self.password},
            {"email": 123, "password": self.password},
            {"email": "   ", "password": self.password},
            {"email": "x" * 255, "password": self.password},
            {"email": self.email, "password": None},
            {"email": self.email, "password": 123},
            {"email": self.email, "password": ""},
        ]:
            with self.subTest(body=body):
                self.assert_validation_error(self.client.post("/api/login", json=body))
        for body, content_type in [
            ("{", "application/json"),
            ('{"email":"user@example.com","password":"secret"}', "text/plain"),
        ]:
            self.assert_validation_error(self.client.post(
                "/api/login", data=body, content_type=content_type
            ))

    def assert_validation_error(self, response):
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.mimetype, "application/json")
        error = response.get_json()["error"]
        self.assertEqual(error["code"], "VALIDATION_ERROR")
        self.assertTrue(error["message"])


if __name__ == "__main__":
    unittest.main()
