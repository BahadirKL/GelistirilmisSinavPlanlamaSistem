from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required
from ._rbac import role_required
from ..extensions import db
from ..models import Exam, ExamRoom
from ..planner import plan_exams

planning_bp = Blueprint("planning", __name__, url_prefix="/planning")

@planning_bp.route("/")
@login_required
@role_required("admin")
def planning_home():
    return render_template("planning/home.html")

@planning_bp.route("/run")
@login_required
@role_required("admin")
def run_planning():
    ExamRoom.query.delete()
    Exam.query.delete()
    db.session.commit()

    result = plan_exams()
    if result["ok"]:
        flash(f"Planlama tamamlandı. Yerleşen ders: {result['placed']} / {result['total']}", "success")
    else:
        flash("Planlama kısmen tamamlandı: " + result["msg"], "warning")
    return redirect(url_for("schedule.view_schedule"))
