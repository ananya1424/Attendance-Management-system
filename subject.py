from extensions import db

class Subject(db.Model):
    __tablename__ = 'subjects'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    teacher_name = db.Column(db.String(100), nullable=False)
    course = db.Column(db.String(20), nullable=False)
    year = db.Column(db.String(10), nullable=False)

    # ✅ FIXED
    attendance_records = db.relationship(
        'Attendance',
        back_populates='subject',
        lazy=True
    )

    def __repr__(self):
        return f"<Subject {self.name}>"