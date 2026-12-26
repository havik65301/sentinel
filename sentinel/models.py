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

    services = db.relationship("MonitoredService", back_populates="owner")

    def check_password(self, candidate_password):
        return check_password_hash(self.password_hash, candidate_password)


class MonitoredService(db.Model):
    __tablename__ = "monitored_services"
    __table_args__ = (
        db.CheckConstraint(
            "status IN ('unknown', 'up', 'down')", name="ck_monitored_services_status"
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(120), nullable=False)
    url = db.Column(db.String(2048), nullable=False)
    status = db.Column(
        db.String(20), nullable=False, default="unknown", server_default="unknown"
    )
    created_at = db.Column(
        db.DateTime, nullable=False, server_default=db.func.now()
    )
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    owner = db.relationship("User", back_populates="services")
