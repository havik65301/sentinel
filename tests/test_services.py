import unittest
from datetime import datetime, timedelta, timezone

import jwt

from sentinel import create_app
from sentinel.extensions import db
from sentinel.models import MonitoredService, User


class ServiceCreationTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.app.config["JWT_SECRET"] = "test-only-service-signing-secret-at-least-32-characters"
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        db.session.add_all([
            User(id=1, email="a@example.com", password_hash="fixture"),
            User(id=2, email="b@example.com", password_hash="fixture"),
        ])
        db.session.commit()
        token = jwt.encode({
            "sub": "1", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)
        }, self.app.config["JWT_SECRET"], algorithm="HS256")
        self.headers = {"Authorization": f"Bearer {token}"}
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()

    def test_listing_filters_by_owner_and_orders_by_id_even_for_admin(self):
        db.session.get(User, 1).role = "admin"
        db.session.add_all([
            MonitoredService(id=30, name="Later", url="https://later.example", user_id=1),
            MonitoredService(id=10, name="Earlier", url="https://earlier.example", user_id=1),
            MonitoredService(id=20, name="Other", url="https://other.example", user_id=2),
        ])
        db.session.commit()
        response = self.client.get("/api/services?user_id=2", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["total"], 2)
        self.assertEqual([item["id"] for item in body["items"]], [10, 30])
        for item in body["items"]:
            self.assertEqual(set(item), {"id", "name", "url", "status", "created_at", "user_id"})
            self.assertEqual(item["user_id"], 1)
            datetime.fromisoformat(item["created_at"])

    def test_listing_empty_collection(self):
        response = self.client.get("/api/services", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "page": 1, "per_page": 20, "total": 0, "pages": 0, "items": []
        })

    def test_pagination_slices_and_counts_only_owned_records(self):
        db.session.add_all([
            MonitoredService(name=f"Service {i}", url="https://example.com", user_id=1)
            for i in range(55)
        ] + [MonitoredService(name="Other", url="https://other.example", user_id=2)])
        db.session.commit()
        for page, size in ((1, 20), (2, 20), (3, 15), (4, 0)):
            response = self.client.get(f"/api/services?page={page}&per_page=20", headers=self.headers)
            self.assertEqual(response.status_code, 200)
            body = response.get_json()
            self.assertEqual((body["page"], body["per_page"], body["total"], body["pages"]), (page, 20, 55, 3))
            self.assertEqual([item["id"] for item in body["items"]], list(range((page-1)*20+1, (page-1)*20+size+1)))

    def test_invalid_pagination(self):
        for query in ("page=0", "page=bad", "per_page=0", "per_page=51", "per_page=1.5"):
            response = self.client.get("/api/services?" + query, headers=self.headers)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.get_json()["error"]["code"], "VALIDATION_ERROR")

    def test_listing_missing_user(self):
        db.session.delete(db.session.get(User, 1))
        db.session.commit()
        response = self.client.get("/api/services", headers=self.headers)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json(), {"error": {
            "code": "USER_NOT_FOUND", "message": "User not found"
        }})

    def test_listing_requires_valid_token(self):
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            response = self.client.get("/api/services", headers=headers)
            self.assertEqual(response.status_code, 401)

    def seed_service(self, owner=1):
        service = MonitoredService(name="Original", url="https://example.com", user_id=owner)
        db.session.add(service)
        db.session.commit()
        return service.id

    def test_partial_updates_preserve_server_fields(self):
        service_id = self.seed_service()
        original_time = db.session.get(MonitoredService, service_id).created_at.isoformat()
        response = self.client.patch(f"/api/services/{service_id}", headers=self.headers,
                                     json={"name": " Renamed "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "id": service_id, "name": "Renamed", "url": "https://example.com",
            "user_id": 1, "status": "unknown", "created_at": original_time,
        })
        response = self.client.patch(f"/api/services/{service_id}", headers=self.headers,
                                     json={"url": " https://new.example/path "})
        self.assertEqual(response.status_code, 200)
        db.session.remove()
        service = db.session.get(MonitoredService, service_id)
        self.assertEqual(service.name, "Renamed")
        self.assertEqual(service.url, "https://new.example/path")

    def test_invalid_updates_do_not_change_service(self):
        service_id = self.seed_service()
        bodies = [None, [], {}, {"name": " "}, {"url": "/relative"}, {"name": "x" * 121},
                  {"url": None}, {"name": False}]
        bodies += [{"name": "Changed", field: "bad"}
                   for field in ("id", "user_id", "created_at", "status", "role")]
        for body in bodies:
            with self.subTest(body=body):
                response = self.client.patch(f"/api/services/{service_id}",
                                             headers=self.headers, json=body)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(db.session.get(MonitoredService, service_id).name, "Original")

    def test_update_and_delete_enforce_ownership_even_for_admin(self):
        service_id = self.seed_service(owner=2)
        db.session.get(User, 1).role = "admin"
        db.session.commit()
        for method in ("PATCH", "DELETE"):
            response = self.client.open(f"/api/services/{service_id}", method=method,
                                        headers=self.headers, json={"name": "Changed"})
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.get_json()["error"]["code"], "FORBIDDEN")
        self.assertEqual(db.session.get(MonitoredService, service_id).name, "Original")

    def test_delete_persists_and_repeated_delete_returns_404(self):
        service_id = self.seed_service()
        response = self.client.delete(f"/api/services/{service_id}", headers=self.headers)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.data, b"")
        db.session.remove()
        self.assertIsNone(db.session.get(MonitoredService, service_id))
        response = self.client.delete(f"/api/services/{service_id}", headers=self.headers)
        self.assertEqual(response.status_code, 404)

    def test_update_and_delete_errors(self):
        for method in ("PATCH", "DELETE"):
            for headers in ({}, {"Authorization": "Bearer invalid"}):
                response = self.client.open("/api/services/999", method=method, headers=headers)
                self.assertEqual(response.status_code, 401)
            response = self.client.open("/api/services/999", method=method,
                                        headers=self.headers, json={"name": "Changed"})
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.get_json()["error"]["code"], "SERVICE_NOT_FOUND")
        db.session.delete(db.session.get(User, 1))
        db.session.commit()
        for method in ("PATCH", "DELETE"):
            response = self.client.open("/api/services/999", method=method, headers=self.headers)
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.get_json()["error"]["code"], "USER_NOT_FOUND")

    def test_creation_ignores_server_fields_and_persists_token_owner(self):
        response = self.client.post("/api/services", headers=self.headers, json={
            "name": " Example ", "url": " https://example.com ",
            "user_id": 2, "id": 999, "status": "up", "created_at": "fake",
        })
        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertEqual(set(body), {"id", "name", "url", "status", "created_at", "user_id"})
        self.assertEqual(body["name"], "Example")
        self.assertEqual(body["url"], "https://example.com")
        self.assertEqual(body["status"], "unknown")
        self.assertEqual(body["user_id"], 1)
        self.assertNotEqual(body["id"], 999)
        datetime.fromisoformat(body["created_at"])
        db.session.remove()
        service = db.session.get(MonitoredService, body["id"])
        self.assertEqual(service.owner.id, 1)
        self.assertEqual(len(db.session.get(User, 2).services), 0)

    def test_invalid_input_creates_nothing(self):
        bodies = [None, [], "text", {}, {"name": "Example"}, {"url": "https://example.com"}]
        bodies += [{"name": name, "url": "https://example.com"} for name in (None, 1, " ", "x" * 121)]
        bodies += [{"name": "Example", "url": url} for url in (
            None, 1, " ", "x" * 2049, "/relative", "ftp://example.com",
            "https://", "https://bad host", "http://[invalid", "https://example.com:bad",
        )]
        bodies += [{"name": "Example", "url": "https://example.com", "unexpected": True}]
        for body in bodies:
            with self.subTest(body=body):
                response = self.client.post("/api/services", headers=self.headers, json=body)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json()["error"]["code"], "VALIDATION_ERROR")
        for data, content_type in (("{", "application/json"), ('{}', "text/plain")):
            response = self.client.post(
                "/api/services", headers=self.headers, data=data, content_type=content_type
            )
            self.assertEqual(response.status_code, 400)
        self.assertEqual(db.session.query(MonitoredService).count(), 0)

    def test_missing_user(self):
        db.session.delete(db.session.get(User, 1))
        db.session.commit()
        response = self.client.post("/api/services", headers=self.headers, json={
            "name": "Example", "url": "https://example.com"
        })
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"]["code"], "USER_NOT_FOUND")
        self.assertEqual(db.session.query(MonitoredService).count(), 0)

    def test_requires_authentication(self):
        response = self.client.post("/api/services", json={
            "name": "Example", "url": "https://example.com"
        })
        self.assertEqual(response.status_code, 401)
        self.assertEqual(db.session.query(MonitoredService).count(), 0)


if __name__ == "__main__":
    unittest.main()
