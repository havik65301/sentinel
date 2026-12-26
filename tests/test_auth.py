import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt

from sentinel import create_app
from sentinel.extensions import db
from sentinel.models import User


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.secret = "test-only-signing-secret-at-least-48-characters-long"
        self.app.config["JWT_SECRET"] = self.secret
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        user = User(id=42, email="caller@example.com", password_hash="private-test-hash")
        db.session.add(user)
        db.session.commit()
        self.profile = {
            "id": user.id,
            "email": user.email,
            "created_at": user.created_at.isoformat(),
        }
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()

    def token(self, **overrides):
        payload = {
            "sub": "42",
            "role": "user",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        }
        payload.update(overrides)
        return jwt.encode(payload, self.secret, algorithm="HS256")

    def assert_unauthorized(self, header=None):
        headers = {"Authorization": header} if header is not None else {}
        response = self.client.get("/api/me", headers=headers)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json(), {"error": {
            "code": "UNAUTHORIZED", "message": "A valid bearer token is required"
        }})

    def test_valid_token_sets_integer_user_id(self):
        response = self.client.get(
            "/api/me", headers={"Authorization": f"Bearer {self.token()}"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), self.profile)
        self.assertIsInstance(response.get_json()["id"], int)

    def test_missing_user_returns_404(self):
        db.session.delete(db.session.get(User, 42))
        db.session.commit()
        response = self.client.get(
            "/api/me", headers={"Authorization": f"Bearer {self.token()}"}
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json(), {"error": {
            "code": "USER_NOT_FOUND", "message": "User not found"
        }})

    def test_profile_identity_comes_only_from_token(self):
        db.session.add(User(
            id=43, email="other@example.com", password_hash="another-private-hash"
        ))
        db.session.commit()
        response = self.client.get(
            "/api/me?id=43&user_id=43",
            json={"id": 43, "user_id": 43},
            headers={"Authorization": f"Bearer {self.token()}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), self.profile)

    def test_invalid_headers(self):
        for header in (None, "", "Bearer", "Basic abc", "Bearer abc extra", "Bearer invalid"):
            with self.subTest(header=header):
                self.assert_unauthorized(header)

    def test_expired_token_has_distinct_message(self):
        expired = self.token(exp=datetime.now(timezone.utc) - timedelta(seconds=10))
        response = self.client.get(
            "/api/me", headers={"Authorization": f"Bearer {expired}"}
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json(), {"error": {
            "code": "UNAUTHORIZED", "message": "Token has expired"
        }})

    def test_invalid_tokens(self):
        wrong_signature = jwt.encode(
            {"sub": "42", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
            "different-test-signing-secret-at-least-32-characters", algorithm="HS256",
        )
        wrong_algorithm = jwt.encode(
            {"sub": "42", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
            self.secret, algorithm="HS384",
        )
        missing_exp = jwt.encode({"sub": "42"}, self.secret, algorithm="HS256")
        missing_sub = jwt.encode(
            {"exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
            self.secret, algorithm="HS256",
        )
        for token in (
            wrong_signature, wrong_algorithm, missing_exp, missing_sub,
            self.token(sub="not-an-integer"), self.token(sub=42), self.token(sub=None),
        ):
            with self.subTest(token=token):
                self.assert_unauthorized(f"Bearer {token}")

    def test_public_routes_remain_public(self):
        for path in ("/api/ping", "/api/health"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_admin_route_allows_database_admin(self):
        db.session.get(User, 42).role = "admin"
        db.session.commit()
        response = self.client.get(
            "/api/admin/ping", headers={"Authorization": f"Bearer {self.token()}"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"message": "pong"})

    def test_admin_route_rejects_regular_user_even_with_admin_claim(self):
        response = self.client.get(
            "/api/admin/ping",
            headers={"Authorization": f"Bearer {self.token(role='admin')}"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.get_json(), {"error": {
            "code": "FORBIDDEN", "message": "Admin access required"
        }})

    def test_admin_route_checks_token_before_loading_user(self):
        for header in (None, "Bearer invalid"):
            with self.subTest(header=header):
                headers = {"Authorization": header} if header else {}
                with patch.object(db.session, "get") as lookup:
                    response = self.client.get("/api/admin/ping", headers=headers)
                    self.assertEqual(response.status_code, 401)
                    lookup.assert_not_called()

    def test_admin_route_rejects_deleted_user(self):
        db.session.delete(db.session.get(User, 42))
        db.session.commit()
        response = self.client.get(
            "/api/admin/ping", headers={"Authorization": f"Bearer {self.token()}"}
        )
        self.assertEqual(response.status_code, 403)

    def test_authenticated_request_does_not_authenticate_next_request(self):
        response = self.client.get(
            "/api/me", headers={"Authorization": f"Bearer {self.token()}"}
        )
        self.assertEqual(response.status_code, 200)
        self.assert_unauthorized()


if __name__ == "__main__":
    unittest.main()
