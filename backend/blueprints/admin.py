from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required
from ._rbac import role_required
from ..extensions import db
from ..models import Department, User, Room, Course, ExamRoom

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

ROOM_TYPES = ["Derslik", "Lab", "Amfi", "Dekanlik", "Diger"]

@admin_bp.route("/")
@login_required
@role_required("admin")
def dashboard():
    departments = Department.query.order_by(Department.faculty.asc(), Department.name.asc()).all()
    users = User.query.order_by(User.role.asc(), User.full_name.asc()).all()
    rooms = Room.query.order_by(Room.id.desc()).all()
    courses = Course.query.order_by(Course.id.desc()).limit(20).all()
    return render_template(
        "admin/dashboard.html",
        departments=departments,
        users=users,
        rooms=rooms,
        courses=courses,
        room_types=ROOM_TYPES
    )

@admin_bp.route("/departments/add", methods=["POST"])
@login_required
@role_required("admin")
def add_department():
    faculty = (request.form.get("faculty") or "").strip()
    name = (request.form.get("name") or "").strip()
    if not faculty or not name:
        flash("Fakülte ve bölüm adı zorunlu.", "danger")
        return redirect(url_for("admin.dashboard"))
    db.session.add(Department(faculty=faculty, name=name))
    db.session.commit()
    flash("Bölüm eklendi.", "success")
    return redirect(url_for("admin.dashboard"))

@admin_bp.route("/users/add", methods=["POST"])
@login_required
@role_required("admin")
def add_user():
    full_name = (request.form.get("full_name") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    role = (request.form.get("role") or "dept").strip()
    dept_id = request.form.get("department_id", type=int)
    password = request.form.get("password") or "1234"
    student_no = (request.form.get("student_no") or "").strip() or None

    if not full_name or not email:
        flash("Ad Soyad ve Email zorunlu.", "danger")
        return redirect(url_for("admin.dashboard"))

    if User.query.filter_by(email=email).first():
        flash("Bu email zaten kayıtlı.", "danger")
        return redirect(url_for("admin.dashboard"))
    if student_no and User.query.filter_by(student_no=student_no).first():
        flash("Bu ogrenci numarasi zaten kayitli.", "danger")
        return redirect(url_for("admin.dashboard"))

    u = User(full_name=full_name, email=email, role=role, department_id=dept_id, student_no=student_no)
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    flash("Kullanıcı eklendi.", "success")
    return redirect(url_for("admin.dashboard"))

@admin_bp.route("/rooms/add", methods=["POST"])
@login_required
@role_required("admin")
def add_room():
    name = (request.form.get("name") or "").strip()
    block = (request.form.get("block") or "").strip() or None
    room_type = (request.form.get("room_type") or "").strip() or None
    capacity = request.form.get("capacity", type=int) or 0
    is_suitable = True if request.form.get("is_suitable") == "on" else False
    near_info = (request.form.get("near_info") or "").strip() or None
    if not name:
        flash("Derslik adi zorunlu.", "danger")
        return redirect(url_for("admin.dashboard"))
    db.session.add(Room(
        name=name,
        block=block,
        room_type=room_type,
        capacity=capacity,
        is_suitable=is_suitable,
        near_info=near_info
    ))
    db.session.commit()
    flash("Derslik eklendi.", "success")
    return redirect(url_for("admin.dashboard"))

@admin_bp.route("/rooms/<int:room_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("admin")
def edit_room(room_id):
    room = Room.query.get_or_404(room_id)

    if request.method == "POST":
        room.name = (request.form.get("name") or "").strip()
        room.block = (request.form.get("block") or "").strip() or None
        room.room_type = (request.form.get("room_type") or "").strip() or None
        room.capacity = request.form.get("capacity", type=int) or 0
        room.is_suitable = True if request.form.get("is_suitable") == "on" else False
        room.near_info = (request.form.get("near_info") or "").strip() or None

        if not room.name:
            flash("Derslik adi zorunlu.", "danger")
            return redirect(url_for("admin.edit_room", room_id=room.id))

        db.session.commit()
        flash("Derslik guncellendi.", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin/edit_room.html", room=room, room_types=ROOM_TYPES)

@admin_bp.route("/rooms/<int:room_id>/delete", methods=["POST"])
@login_required
@role_required("admin")
def delete_room(room_id):
    room = Room.query.get_or_404(room_id)
    has_exam = ExamRoom.query.filter_by(room_id=room.id).first()
    required = Course.query.filter_by(required_room_id=room.id).first()

    if has_exam or required:
        flash("Derslik aktif kullanimda, silinemez.", "danger")
        return redirect(url_for("admin.dashboard"))

    db.session.delete(room)
    db.session.commit()
    flash("Derslik silindi.", "info")
    return redirect(url_for("admin.dashboard"))
