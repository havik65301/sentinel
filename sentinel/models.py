from werkzeug.security import check_password_hash

from .extensions import db


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    password_hash = db.Column(db.String(512), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user", server_default="user")
    created_at = db.Column(
        db.DateTime, nullable=False, server_default=db.func.now()
    )

    def check_password(self, candidate_password):
        return check_password_hash(self.password_hash, candidate_password)
