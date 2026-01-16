from flask import Blueprint, render_template
from flask_login import login_required, current_user
from ._rbac import role_required
from ..models import Exam

student_bp = Blueprint("student", __name__, url_prefix="/student")

@student_bp.route("/")
@login_required
@role_required("student")
def dashboard():
    exams = Exam.query.order_by(Exam.day.asc(), Exam.start_time.asc()).all()
    return render_template("student/dashboard.html", exams=exams)
