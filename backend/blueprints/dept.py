from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import current_user, login_required
from ._rbac import role_required
from ..extensions import db
from ..models import Department, User, Course, TeacherAvailability, Room, Enrollment, Exam, ExamRoom
from ..student_import import parse_student_list
from ..turkish_names import generate_students_for_course

dept_bp = Blueprint("dept", __name__, url_prefix="/dept")

ROOM_TYPES = ["Derslik", "Lab", "Amfi", "Dekanlik", "Diger"]

def _duration_from_form(form):
    duration = form.get("exam_duration", type=int) or 60
    custom_hours = form.get("custom_duration_hours", type=int) or 0
    if custom_hours > 0:
        duration = custom_hours * 60
    return max(30, duration)

def _get_or_create_student(dept_id, student_no, full_name):
    student_no = (student_no or "").strip()
    if not student_no:
        return None

    student = User.query.filter_by(student_no=student_no).first()
    if not student:
        email = f"{student_no}@uni.com"
        existing_email = User.query.filter_by(email=email).first()
        if existing_email and existing_email.role == "student":
            student = existing_email
            student.student_no = student_no
        else:
            if existing_email:
                email = f"ogr{student_no}@uni.com"
            student = User(
                full_name=full_name or f"Ogrenci {student_no}",
                email=email,
                role="student",
                department_id=dept_id,
                student_no=student_no
            )
            student.set_password("1234")
            db.session.add(student)
            db.session.flush()
            return student

    if not student.student_no:
        student.student_no = student_no
    if not student.department_id:
        student.department_id = dept_id
    if full_name and student.full_name != full_name:
        student.full_name = full_name
    if student.role != "student":
        student.role = "student"
    return student

def _import_students_to_course(course, raw_list, replace=True):
    rows = parse_student_list(raw_list or "")
    if not rows:
        return 0

    if replace:
        Enrollment.query.filter_by(course_id=course.id).delete(synchronize_session=False)

    unique = {}
    for student_no, full_name in rows:
        if not student_no:
            continue
        if student_no in unique:
            continue
        unique[student_no] = full_name

    for student_no, full_name in unique.items():
        student = _get_or_create_student(course.department_id, student_no, full_name)
        if not student:
            continue
        exists = Enrollment.query.filter_by(course_id=course.id, student_id=student.id).first()
        if not exists:
            db.session.add(Enrollment(course_id=course.id, student_id=student.id))

    course.student_count = len(unique)
    return len(unique)

@dept_bp.route("/")
@login_required
@role_required("dept", "admin")
def dashboard():
    dept_id = current_user.department_id
    if current_user.role == "admin":
        dept_id = request.args.get("dept_id", type=int) or dept_id

    if not dept_id:
        flash("Bölüm atanmadı. Admin kullanıcıya bölüm seçmeli.", "warning")
        return redirect(url_for("admin.dashboard"))

    department = Department.query.get(dept_id)
    teachers = User.query.filter_by(role="teacher", department_id=dept_id).order_by(User.full_name.asc()).all()
    courses = Course.query.filter_by(department_id=dept_id).order_by(Course.id.desc()).all()
    rooms = Room.query.order_by(Room.name.asc()).all()
    return render_template(
        "dept/dashboard.html",
        department=department,
        teachers=teachers,
        courses=courses,
        rooms=rooms,
        room_types=ROOM_TYPES
    )

@dept_bp.route("/courses/add", methods=["POST"])
@login_required
@role_required("dept", "admin")
def add_course():
    dept_id = current_user.department_id
    if current_user.role == "admin":
        dept_id = request.form.get("department_id", type=int) or dept_id
    if not dept_id:
        flash("Bolum atanmadi.", "danger")
        return redirect(url_for("dept.dashboard"))

    name = (request.form.get("name") or "").strip()
    program = (request.form.get("program") or "").strip() or None
    teacher_id = request.form.get("teacher_id", type=int)
    student_count = request.form.get("student_count", type=int) or 0
    exam_duration = _duration_from_form(request.form)
    exam_type = (request.form.get("exam_type") or "yazili").strip()
    has_exam = True if request.form.get("has_exam") == "on" else False
    required_room_id = request.form.get("required_room_id", type=int)
    required_room_type = (request.form.get("required_room_type") or "").strip() or None
    special_note = (request.form.get("special_note") or "").strip() or None
    student_list = request.form.get("student_list") or ""

    if not name:
        flash("Ders adi zorunlu.", "danger")
        return redirect(url_for("dept.dashboard"))

    c = Course(
        name=name,
        program=program,
        department_id=dept_id,
        teacher_id=teacher_id,
        student_count=student_count,
        exam_duration=exam_duration,
        exam_type=exam_type,
        has_exam=has_exam,
        required_room_id=required_room_id,
        required_room_type=required_room_type,
        special_note=special_note
    )
    db.session.add(c)
    db.session.flush()

    imported = _import_students_to_course(c, student_list, replace=True)
    if imported == 0 and student_count > 0:
        generate_students_for_course(dept_id, c.id, student_count)

    db.session.commit()

    flash("Ders eklendi.", "success")
    return redirect(url_for("dept.dashboard"))

@dept_bp.route("/courses/<int:course_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("dept", "admin")
def edit_course(course_id):
    course = Course.query.get_or_404(course_id)
    if current_user.role == "dept" and course.department_id != current_user.department_id:
        abort(403)

    teachers = User.query.filter_by(role="teacher", department_id=course.department_id).order_by(User.full_name.asc()).all()
    rooms = Room.query.order_by(Room.name.asc()).all()

    if request.method == "POST":
        course.name = (request.form.get("name") or "").strip()
        course.program = (request.form.get("program") or "").strip() or None
        course.teacher_id = request.form.get("teacher_id", type=int)
        course.student_count = request.form.get("student_count", type=int) or 0
        course.exam_duration = _duration_from_form(request.form)
        course.exam_type = (request.form.get("exam_type") or "yazili").strip()
        course.has_exam = True if request.form.get("has_exam") == "on" else False
        course.required_room_id = request.form.get("required_room_id", type=int)
        course.required_room_type = (request.form.get("required_room_type") or "").strip() or None
        course.special_note = (request.form.get("special_note") or "").strip() or None

        if not course.name:
            flash("Ders adi zorunlu.", "danger")
            return redirect(url_for("dept.edit_course", course_id=course.id))

        db.session.commit()
        flash("Ders guncellendi.", "success")
        return redirect(url_for("dept.dashboard"))

    return render_template(
        "dept/edit_course.html",
        course=course,
        teachers=teachers,
        rooms=rooms,
        room_types=ROOM_TYPES
    )

@dept_bp.route("/courses/students/import", methods=["POST"])
@login_required
@role_required("dept", "admin")
def import_students():
    course_id = request.form.get("course_id", type=int)
    if not course_id:
        flash("Ders secilmedi.", "warning")
        return redirect(url_for("dept.dashboard"))

    course = Course.query.get_or_404(course_id)
    if current_user.role == "dept" and course.department_id != current_user.department_id:
        abort(403)

    raw_list = request.form.get("student_list") or ""
    replace = True if request.form.get("replace") == "on" else False
    imported = _import_students_to_course(course, raw_list, replace=replace)
    db.session.commit()

    if imported == 0:
        flash("Ogrenci listesi cozumlenemedi.", "warning")
    else:
        flash(f"{imported} ogrenci iceri aktarildi.", "success")
    return redirect(url_for("dept.dashboard"))

@dept_bp.route("/courses/<int:course_id>/delete", methods=["POST"])
@login_required
@role_required("dept", "admin")
def delete_course(course_id):
    course = Course.query.get_or_404(course_id)
    if current_user.role == "dept" and course.department_id != current_user.department_id:
        abort(403)

    exams = Exam.query.filter_by(course_id=course.id).all()
    exam_ids = [e.id for e in exams]
    if exam_ids:
        ExamRoom.query.filter(ExamRoom.exam_id.in_(exam_ids)).delete(synchronize_session=False)
        Exam.query.filter(Exam.id.in_(exam_ids)).delete(synchronize_session=False)

    Enrollment.query.filter_by(course_id=course.id).delete(synchronize_session=False)
    db.session.delete(course)
    db.session.commit()

    flash("Ders silindi.", "info")
    return redirect(url_for("dept.dashboard"))

@dept_bp.route("/teacher/availability/set", methods=["POST"])
@login_required
@role_required("dept", "admin")
def set_teacher_availability():
    teacher_id = request.form.get("teacher_id", type=int)
    days = request.form.getlist("days")

    if not teacher_id:
        flash("Öğretim üyesi seçin.", "danger")
        return redirect(url_for("dept.dashboard"))

    TeacherAvailability.query.filter_by(teacher_id=teacher_id).delete()
    for d in days:
        db.session.add(TeacherAvailability(teacher_id=teacher_id, day=d))
    db.session.commit()

    flash("Müsaitlik kaydedildi.", "success")
    return redirect(url_for("dept.dashboard"))
