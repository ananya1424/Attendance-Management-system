from flask_login import UserMixin
from extensions import db


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id       = db.Column(db.Integer, primary_key=True)
    name     = db.Column(db.String(100), nullable=False)
    email    = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)

    role   = db.Column(db.String(20), nullable=False)   # student / teacher
    course = db.Column(db.String(20))
    year   = db.Column(db.String(10))

    face_registered = db.Column(db.Boolean, default=False)

    attendance_records = db.relationship(
        'Attendance',
        backref='user',
        lazy=True,
        cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<User {self.name} ({self.role})>"
