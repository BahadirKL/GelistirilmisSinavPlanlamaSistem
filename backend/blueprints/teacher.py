from flask import Blueprint, render_template
from flask_login import login_required, current_user
from ._rbac import role_required
from ..models import Course, Exam

teacher_bp = Blueprint("teacher", __name__, url_prefix="/teacher")

@teacher_bp.route("/")
@login_required
@role_required("teacher")
def dashboard():
    courses = Course.query.filter_by(teacher_id=current_user.id).all()
    course_ids = [c.id for c in courses]
    exams = Exam.query.filter(Exam.course_id.in_(course_ids)).order_by(Exam.day.asc(), Exam.start_time.asc()).all() if course_ids else []
    return render_template("teacher/dashboard.html", courses=courses, exams=exams)
