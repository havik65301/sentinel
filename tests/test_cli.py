import unittest

from sentinel import create_app
from sentinel.extensions import db
from sentinel.models import User


class AdminCommandTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        db.session.add_all([
            User(email="admin@example.com", password_hash="existing-hash"),
            User(email="regular@example.com", password_hash="other-hash"),
        ])
        db.session.commit()
        self.runner = self.app.test_cli_runner()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.context.pop()

    def test_promotes_only_selected_account_and_is_repeatable(self):
        for email in (" ADMIN@EXAMPLE.COM ", "admin@example.com"):
            result = self.runner.invoke(args=["promote-admin", email])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("Promoted admin@example.com to admin.", result.output)
        db.session.remove()
        users = {user.email: user for user in db.session.execute(db.select(User)).scalars()}
        self.assertEqual(users["admin@example.com"].role, "admin")
        self.assertEqual(users["admin@example.com"].password_hash, "existing-hash")
        self.assertEqual(users["regular@example.com"].role, "user")

    def test_missing_account_is_not_created(self):
        result = self.runner.invoke(args=["promote-admin", "missing@example.com"])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("User not found", result.output)
        self.assertEqual(db.session.query(User).count(), 2)

    def test_command_has_no_http_route(self):
        self.assertFalse(any("promote" in rule.rule for rule in self.app.url_map.iter_rules()))


if __name__ == "__main__":
    unittest.main()
