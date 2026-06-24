from flask import Flask
from extensions import db, login_manager, mail
import os


def create_app():
    app = Flask(__name__)

    # ================= CONFIG =================
    app.config['SECRET_KEY'] = 'ams-secret-key-2024'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///ams.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # Email Config
    app.config['MAIL_SERVER'] = 'smtp.gmail.com'
    app.config['MAIL_PORT'] = 587
    app.config['MAIL_USE_TLS'] = True
    app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME')
    app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD')
    app.config['MAIL_DEFAULT_SENDER'] = app.config['MAIL_USERNAME']

    # Face Data Directory
    base_dir = os.path.abspath(os.path.dirname(__file__))
    face_dir = os.path.join(base_dir, 'face_data')
    os.makedirs(face_dir, exist_ok=True)
    app.config['FACE_DATA_DIR'] = face_dir

    # ================= INIT EXTENSIONS =================
    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)

    login_manager.login_view = 'auth.login'
    login_manager.login_message_category = 'info'

    # ================= IMPORT MODELS =================
    from models.user import User
    from models.subject import Subject
    from models.attendance import Attendance

    # ================= USER LOADER =================
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # ================= ROUTES =================
    from routes.auth import auth_bp
    from routes.student import student_bp
    from routes.teacher import teacher_bp
    from routes.attendance import attendance_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(teacher_bp)
    app.register_blueprint(attendance_bp)

    # ================= DB INIT =================
    with app.app_context():
        db.create_all()
        seed_data()

    return app


# ================= SEED DATA =================
def seed_data():
    from models.user import User
    from models.subject import Subject
    from models.attendance import Attendance
    from werkzeug.security import generate_password_hash
    from datetime import date, timedelta, time
    import random

    from utils.data import student_data, subject_data

    # ================= PREVENT DUPLICATE SEED =================
    if User.query.filter_by(email='teacher@ams.com').first():
        return

    # ================= TEACHER =================
    teacher = User(
        name='Dr. Priya Sharma',
        email='teacher@ams.com',
        password=generate_password_hash('teacher123'),
        role='teacher'
    )
    db.session.add(teacher)

    # ================= STUDENTS =================
    students = []

    # existing dataset + demo students
    extended_students = student_data + [
        ('Rohit Gupta', 'rohit@ams.com', 'BCA', '3rd'),
        ('Snehal Patil', 'snehal@ams.com', 'BSc', '3rd'),
        ('Suresh Jain', 'sureshj@ams.com', 'BCom', '2nd')
    ]

    for name, email, course, year in extended_students:
        if not User.query.filter_by(email=email).first():
            s = User(
                name=name,
                email=email,
                password=generate_password_hash('student123'),
                role='student',
                course=course,
                year=year
            )
            db.session.add(s)
            students.append(s)

    # ================= SUBJECTS =================
    subjects = []

    for item in subject_data:
        name = item[0]
        teacher_name = item[1]
        teacher_email = item[2]
        course = item[3]
        year = item[4]

        sub = Subject(
            name=name,
            teacher_name=teacher_name,
            course=course,
            year=year
        )

        db.session.add(sub)
        subjects.append(sub)

    db.session.flush()

    # ================= ATTENDANCE =================
    today = date.today()
    class_times = [time(9, 0), time(11, 0), time(14, 0)]

    subject_student_map = {}

    for sub in subjects:
        matched = [s for s in students if s.course == sub.course and s.year == sub.year]
        subject_student_map[sub.id] = matched

    for day_offset in range(30, 0, -1):
        record_date = today - timedelta(days=day_offset)

        if record_date.weekday() >= 5:
            continue

        for sub in subjects:
            matched_students = subject_student_map.get(sub.id, [])

            if not matched_students:
                continue

            if random.random() > 0.7:
                continue

            class_time = random.choice(class_times)

            for student in matched_students:
                status = 'Present' if random.random() < 0.80 else 'Absent'

                db.session.add(Attendance(
                    student_id=student.id,
                    subject_id=sub.id,
                    subject_name=sub.name,
                    course=sub.course,
                    year=sub.year,
                    date=record_date,
                    time=class_time,
                    status=status,
                    teacher_name=sub.teacher_name
                ))

    db.session.commit()


# ================= RUN =================
if __name__ == '__main__':
    app = create_app()
    app.run(debug=True)