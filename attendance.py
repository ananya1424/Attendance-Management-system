from flask import Blueprint, render_template, jsonify, request
from flask_login import login_required, current_user
from models.attendance import Attendance
from models.subject import Subject
from models.user import User
from app import db
from datetime import datetime, date, timedelta
from utils.face_utils import recognize_face_from_base64, detect_faces_in_frame, is_model_trained
from utils.email_utils import send_bulk_absence_emails

attendance_bp = Blueprint('attendance', __name__, url_prefix='/attendance')

@attendance_bp.route('/take')
@login_required
def take():
    if current_user.role != 'teacher':
        return render_template('403.html'), 403
    subjects = Subject.query.all()
    return render_template('take_attendance.html', subjects=subjects)

@attendance_bp.route('/api/detect', methods=['POST'])
@login_required
def detect():
    """Detect faces in a frame - for live preview."""
    data = request.get_json()
    frame = data.get('frame')
    if not frame:
        return jsonify({'error': 'No frame'}), 400
    annotated, count = detect_faces_in_frame(frame)
    return jsonify({'annotated': annotated, 'face_count': count})

@attendance_bp.route('/api/recognize', methods=['POST'])
@login_required
def recognize():
    """Recognize faces and return matched student IDs."""
    data = request.get_json()
    frame = data.get('frame')
    if not frame:
        return jsonify({'error': 'No frame'}), 400

    if not is_model_trained():
        return jsonify({'recognized': [], 'message': 'No face model trained yet. Register students first.'})

    recognized_ids = recognize_face_from_base64(frame)
    students = []
    for uid in recognized_ids:
        u = User.query.get(uid)
        if u:
            students.append({'id': u.id, 'name': u.name, 'course': u.course, 'year': u.year})

    return jsonify({'recognized': students, 'count': len(students)})

@attendance_bp.route('/api/submit', methods=['POST'])
@login_required
def submit():
    """Submit final attendance for a session."""
    if current_user.role != 'teacher':
        return jsonify({'error': 'Forbidden'}), 403

    data = request.get_json()
    teacher_name = data.get('teacher_name', current_user.name)
    subject_name = data.get('subject_name')
    course = data.get('course')
    year = data.get('year')
    present_ids = data.get('present_ids', [])

    if not subject_name or not course or not year:
        return jsonify({'success': False, 'message': 'Missing required fields'})

    now = datetime.now()
    today = now.date()
    current_time = now.time()

    # Get subject object for subject_id
    subject_obj = Subject.query.filter_by(name=subject_name).first()

    # Get all students in this course/year
    all_students = User.query.filter_by(role='student', course=course, year=year).all()

    if not all_students:
        return jsonify({'success': False, 'message': f'No students found for {course} {year}'})

    # Avoid duplicate attendance (cooldown: same student, subject, date)
    existing_today = {
        r.student_id for r in Attendance.query.filter_by(
            subject_name=subject_name, date=today
        ).all()
    }

    records_added = []
    absent_students = []

    for student in all_students:
        if student.id in existing_today:
            continue  # skip duplicates

        status = 'Present' if student.id in present_ids else 'Absent'

        rec = Attendance(
            student_id=student.id,
            subject_id=subject_obj.id if subject_obj else None,
            subject_name=subject_name,
            course=course,
            year=year,
            date=today,
            time=current_time,
            status=status,
            teacher_name=teacher_name
        )
        db.session.add(rec)
        records_added.append({'name': student.name, 'status': status})

        if status == 'Absent':
            absent_students.append(student)

    db.session.commit()

    # Send absence emails
    email_results = []
    if absent_students:
        date_str = today.strftime('%B %d, %Y')
        time_str = current_time.strftime('%I:%M %p')
        email_results = send_bulk_absence_emails(absent_students, subject_name, date_str, time_str)

    return jsonify({
        'success': True,
        'message': f'Attendance saved for {len(records_added)} students',
        'present_count': len(present_ids),
        'absent_count': len(absent_students),
        'total': len(all_students),
        'email_results': email_results,
        'records': records_added
    })

@attendance_bp.route('/api/students', methods=['GET'])
@login_required
def get_students():
    """Return students for a given course and year — used by manual marking."""
    course = request.args.get('course', '').strip()
    year   = request.args.get('year', '').strip()

    if not course or not year:
        return jsonify({'error': 'course and year are required'}), 400

    students = User.query.filter_by(role='student', course=course, year=year).all()
    return jsonify({
        'students': [
            {'id': s.id, 'name': s.name, 'course': s.course, 'year': s.year}
            for s in students
        ]
    })

@attendance_bp.route('/history')
@login_required
def history():
    if current_user.role != 'teacher':
        return render_template('403.html'), 403

    page = request.args.get('page', 1, type=int)
    records = Attendance.query.order_by(Attendance.date.desc(), Attendance.time.desc()).paginate(page=page, per_page=30)
    return render_template('attendance_history.html', records=records)
