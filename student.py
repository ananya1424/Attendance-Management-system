from flask import Blueprint, render_template, jsonify, request
from flask_login import login_required, current_user
from models.attendance import Attendance
from models.subject import Subject
from app import db
from sqlalchemy import func
from datetime import datetime, timedelta

student_bp = Blueprint('student', __name__, url_prefix='/student')

@student_bp.route('/dashboard')
@login_required
def dashboard():
    if current_user.role != 'student':
        return render_template('403.html'), 403

    # Get all attendance for this student
    records = Attendance.query.filter_by(student_id=current_user.id).order_by(Attendance.date.desc()).all()

    # Subject-wise stats
    subject_stats = {}
    for rec in records:
        if rec.subject_name not in subject_stats:
            subject_stats[rec.subject_name] = {'present': 0, 'absent': 0}
        if rec.status == 'Present':
            subject_stats[rec.subject_name]['present'] += 1
        else:
            subject_stats[rec.subject_name]['absent'] += 1

    # Compute percentages
    for subj, counts in subject_stats.items():
        total = counts['present'] + counts['absent']
        counts['total'] = total
        counts['percentage'] = round((counts['present'] / total * 100), 1) if total > 0 else 0

    total_classes = len(records)
    total_present = sum(1 for r in records if r.status == 'Present')
    overall_pct = round((total_present / total_classes * 100), 1) if total_classes > 0 else 0

    recent_records = records[:10]

    return render_template('student_dashboard.html',
                           subject_stats=subject_stats,
                           records=recent_records,
                           total_classes=total_classes,
                           total_present=total_present,
                           total_absent=total_classes - total_present,
                           overall_pct=overall_pct)

@student_bp.route('/attendance-data')
@login_required
def attendance_data():
    if current_user.role != 'student':
        return jsonify({'error': 'Forbidden'}), 403

    records = Attendance.query.filter_by(student_id=current_user.id).all()
    subject_data = {}
    for rec in records:
        if rec.subject_name not in subject_data:
            subject_data[rec.subject_name] = {'present': 0, 'absent': 0}
        if rec.status == 'Present':
            subject_data[rec.subject_name]['present'] += 1
        else:
            subject_data[rec.subject_name]['absent'] += 1

    return jsonify(subject_data)

@student_bp.route('/register-face')
@login_required
def register_face():
    if current_user.role != 'student':
        return render_template('403.html'), 403
    return render_template('register_face.html')

@student_bp.route('/save-face', methods=['POST'])
@login_required
def save_face():
    if current_user.role != 'student':
        return jsonify({'error': 'Forbidden'}), 403

    data = request.get_json()
    images = data.get('images', [])

    if not images:
        return jsonify({'success': False, 'message': 'No images provided'})

    from utils.face_utils import save_face_samples
    saved = save_face_samples(current_user.id, images)

    if saved > 0:
        current_user.face_registered = True
        from app import db
        db.session.commit()
        return jsonify({'success': True, 'message': f'Face registered successfully ({saved} samples saved)'})
    else:
        return jsonify({'success': False, 'message': 'No face detected in images. Please try again with better lighting.'})
