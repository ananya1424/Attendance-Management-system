from flask import Blueprint, render_template, jsonify, request, flash, redirect, url_for
from flask_login import login_required, current_user
from models.attendance import Attendance
from models.subject import Subject
from models.user import User
from app import db
from datetime import datetime, timedelta, date
from sqlalchemy import func

teacher_bp = Blueprint('teacher', __name__, url_prefix='/teacher')

@teacher_bp.route('/dashboard')
@login_required
def dashboard():
    if current_user.role != 'teacher':
        return render_template('403.html'), 403

    students = User.query.filter_by(role='student').all()
    subjects = Subject.query.all()
    total_students = len(students)
    today = date.today()

    today_records = Attendance.query.filter_by(date=today).all()
    today_present = sum(1 for r in today_records if r.status == 'Present')
    today_absent = sum(1 for r in today_records if r.status == 'Absent')

    # Recent students for dashboard table (latest 5)
    recent_students = User.query.filter_by(role='student').order_by(User.id.desc()).limit(5).all()

    # Overall attendance stats for student-wise analysis
    student_stats = []
    all_records = Attendance.query.all()
    for s in students:
        s_records = [r for r in all_records if r.student_id == s.id]
        total = len(s_records)
        present = sum(1 for r in s_records if r.status == 'Present')
        pct = round((present / total * 100), 1) if total > 0 else 0
        student_stats.append({
            'id': s.id,
            'name': s.name,
            'course': s.course,
            'year': s.year,
            'total': total,
            'present': present,
            'absent': total - present,
            'percentage': pct
        })

    return render_template('teacher_dashboard.html',
                           total_students=total_students,
                           subjects=subjects,
                           today_present=today_present,
                           today_absent=today_absent,
                           today=today.strftime('%B %d, %Y'),
                           recent_students=recent_students,
                           student_stats=student_stats)

@teacher_bp.route('/reports')
@login_required
def reports():
    if current_user.role != 'teacher':
        return render_template('403.html'), 403

    course_filter = request.args.get('course', '')
    year_filter = request.args.get('year', '')
    subject_filter = request.args.get('subject', '')
    report_type = request.args.get('type', 'daily')

    today = date.today()
    if report_type == 'weekly':
        start_date = today - timedelta(days=7)
    elif report_type == 'monthly':
        start_date = today - timedelta(days=30)
    else:
        start_date = today

    query = Attendance.query.filter(Attendance.date >= start_date)
    if subject_filter:
        query = query.filter_by(subject_name=subject_filter)
    if course_filter:
        query = query.filter_by(course=course_filter)
    if year_filter:
        query = query.filter_by(year=year_filter)

    records = query.order_by(Attendance.date.desc()).all()

    # Per-student stats
    students = User.query.filter_by(role='student')
    if course_filter:
        students = students.filter_by(course=course_filter)
    if year_filter:
        students = students.filter_by(year=year_filter)
    students = students.all()

    student_stats = []
    for s in students:
        s_records = [r for r in records if r.student_id == s.id]
        total = len(s_records)
        present = sum(1 for r in s_records if r.status == 'Present')
        absent = total - present
        pct = round((present / total * 100), 1) if total > 0 else 0
        student_stats.append({
            'id': s.id,
            'name': s.name,
            'course': s.course,
            'year': s.year,
            'total': total,
            'present': present,
            'absent': absent,
            'percentage': pct
        })

    subjects = Subject.query.all()
    subject_names = list(set(r.subject_name for r in Attendance.query.all()))

    return render_template('reports.html',
                           student_stats=student_stats,
                           records=records[:50],
                           subjects=subjects,
                           subject_names=subject_names,
                           course_filter=course_filter,
                           year_filter=year_filter,
                           subject_filter=subject_filter,
                           report_type=report_type,
                           total_present=sum(1 for r in records if r.status == 'Present'),
                           total_absent=sum(1 for r in records if r.status == 'Absent'),
                           total_records=len(records))

@teacher_bp.route('/api/chart-data')
@login_required
def chart_data():
    if current_user.role != 'teacher':
        return jsonify({'error': 'Forbidden'}), 403

    report_type = request.args.get('type', 'daily')
    today = date.today()

    if report_type == 'weekly':
        start_date = today - timedelta(days=7)
    elif report_type == 'monthly':
        start_date = today - timedelta(days=30)
    else:
        start_date = today

    records = Attendance.query.filter(Attendance.date >= start_date).all()

    # Daily breakdown
    daily_data = {}
    for r in records:
        d = r.date.strftime('%Y-%m-%d')
        if d not in daily_data:
            daily_data[d] = {'present': 0, 'absent': 0}
        daily_data[d][r.status.lower()] += 1

    # Subject breakdown
    subject_data = {}
    for r in records:
        if r.subject_name not in subject_data:
            subject_data[r.subject_name] = {'present': 0, 'absent': 0}
        subject_data[r.subject_name][r.status.lower()] += 1

    # Student-wise attendance percentages
    students = User.query.filter_by(role='student').all()
    student_data = []
    for s in students:
        s_records = [r for r in records if r.student_id == s.id]
        total = len(s_records)
        present = sum(1 for r in s_records if r.status == 'Present')
        pct = round((present / total * 100), 1) if total > 0 else 0
        student_data.append({'name': s.name, 'percentage': pct, 'present': present, 'total': total})

    return jsonify({
        'daily': daily_data,
        'subjects': subject_data,
        'students': student_data,
        'total_present': sum(1 for r in records if r.status == 'Present'),
        'total_absent': sum(1 for r in records if r.status == 'Absent')
    })

@teacher_bp.route('/students')
@login_required
def students():
    if current_user.role != 'teacher':
        return render_template('403.html'), 403
    students = User.query.filter_by(role='student').all()
    return render_template('students.html', students=students)


# ===== DATA MANAGEMENT: DELETE ROUTES =====

@teacher_bp.route('/data-management')
@login_required
def data_management():
    """Data management page — delete students and/or attendance data."""
    if current_user.role != 'teacher':
        return render_template('403.html'), 403

    total_students = User.query.filter_by(role='student').count()
    total_attendance = Attendance.query.count()
    return render_template('data_management.html',
                           total_students=total_students,
                           total_attendance=total_attendance)


@teacher_bp.route('/delete/attendance', methods=['POST'])
@login_required
def delete_attendance():
    """Delete all attendance records after confirmation."""
    if current_user.role != 'teacher':
        return jsonify({'error': 'Forbidden'}), 403

    confirm = request.form.get('confirm', '')
    if confirm != 'DELETE':
        flash('Confirmation text did not match. No records were deleted.', 'danger')
        return redirect(url_for('teacher.data_management'))

    count = Attendance.query.count()
    Attendance.query.delete()
    db.session.commit()
    flash(f'✅ Successfully deleted {count} attendance records.', 'success')
    return redirect(url_for('teacher.data_management'))


@teacher_bp.route('/delete/student/<int:student_id>', methods=['POST'])
@login_required
def delete_student(student_id):
    """Delete a single student and their attendance records."""
    if current_user.role != 'teacher':
        return jsonify({'error': 'Forbidden'}), 403

    student = User.query.get_or_404(student_id)
    if student.role != 'student':
        flash('Cannot delete non-student accounts.', 'danger')
        return redirect(url_for('teacher.students'))

    name = student.name
    db.session.delete(student)  # cascade deletes attendance via relationship
    db.session.commit()
    flash(f'✅ Student "{name}" and their attendance records have been deleted.', 'success')
    return redirect(url_for('teacher.students'))


@teacher_bp.route('/delete/all-students', methods=['POST'])
@login_required
def delete_all_students():
    """Delete ALL students and ALL attendance records after confirmation."""
    if current_user.role != 'teacher':
        return jsonify({'error': 'Forbidden'}), 403

    confirm = request.form.get('confirm', '')
    if confirm != 'DELETE ALL':
        flash('Confirmation text did not match. No data was deleted.', 'danger')
        return redirect(url_for('teacher.data_management'))

    student_count = User.query.filter_by(role='student').count()
    # Delete attendance first (or rely on cascade)
    Attendance.query.delete()
    User.query.filter_by(role='student').delete()
    db.session.commit()
    flash(f'✅ Successfully deleted {student_count} students and all their attendance records.', 'success')
    return redirect(url_for('teacher.data_management'))