from flask import Blueprint, render_template, request
from flask_login import current_user, login_required
from ..extensions import db
from ..models import Exam, Department, Course

schedule_bp = Blueprint("schedule", __name__, url_prefix="")

def exam_to_row(exam):
    rooms = [er.room.name for er in exam.exam_rooms]
    return {
        "course": exam.course.name,
        "program": exam.course.program or "-",
        "faculty": exam.department.faculty,
        "department": exam.department.name,
        "day": exam.day,
        "start": exam.start_time,
        "duration": exam.duration,
        "type": exam.exam_type,
        "rooms": ", ".join(rooms) if rooms else "-",
    }

@schedule_bp.route("/schedule")
@login_required
def view_schedule():
    dept_id = request.args.get("dept_id", type=int)
    program = (request.args.get("program") or "").strip() or None
    exams_q = Exam.query

    # Role-based filters (strict)
    if current_user.role == "dept" and current_user.department_id:
        exams_q = exams_q.filter_by(department_id=current_user.department_id)
    elif current_user.role == "teacher":
        courses = Course.query.filter_by(teacher_id=current_user.id).all()
        course_ids = [c.id for c in courses]
        exams_q = exams_q.filter(Exam.course_id.in_(course_ids)) if course_ids else exams_q.filter_by(course_id=-1)
    elif current_user.role == "student":
        # Students are assumed to take all courses.
        pass

    # Optional admin filter
    if dept_id:
        exams_q = exams_q.filter_by(department_id=dept_id)
    if program:
        exams_q = exams_q.join(Course).filter(Course.program == program)

    exams = exams_q.order_by(Exam.day.asc(), Exam.start_time.asc()).all()
    rows = [exam_to_row(e) for e in exams]

    departments = Department.query.order_by(Department.faculty.asc(), Department.name.asc()).all()
    programs = [
        p for (p,) in db.session.query(Course.program)
        .filter(Course.program.isnot(None), Course.program != "")
        .distinct()
        .order_by(Course.program.asc())
        .all()
    ]
    return render_template(
        "schedule.html",
        rows=rows,
        departments=departments,
        programs=programs,
        selected_dept_id=dept_id,
        selected_program=program
    )
