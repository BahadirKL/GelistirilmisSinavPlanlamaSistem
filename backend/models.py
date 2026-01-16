from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from .extensions import db

# ---- Core entities ----

class Department(db.Model):
    __tablename__ = "departments"
    id = db.Column(db.Integer, primary_key=True)
    faculty = db.Column(db.String(120), nullable=False)   # Fakülte
    name = db.Column(db.String(120), nullable=False)      # Bölüm

    def label(self):
        return f"{self.faculty} / {self.name}"

class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    student_no = db.Column(db.String(20), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # admin | dept | teacher | student
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=True)
    department = db.relationship("Department", backref="users", foreign_keys=[department_id])

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

class Course(db.Model):
    __tablename__ = "courses"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    program = db.Column(db.String(120), nullable=True)  # Program / MYO
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    department = db.relationship("Department", backref="courses", foreign_keys=[department_id])

    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    teacher = db.relationship("User", foreign_keys=[teacher_id])

    student_count = db.Column(db.Integer, nullable=False, default=0)

    exam_duration = db.Column(db.Integer, nullable=False, default=60)  # 30/60/90/120
    exam_type = db.Column(db.String(50), nullable=False, default="yazili")  # yazili/uygulama/proje/...
    has_exam = db.Column(db.Boolean, nullable=False, default=True)
    required_room_id = db.Column(db.Integer, db.ForeignKey("rooms.id"), nullable=True)
    required_room = db.relationship("Room", foreign_keys=[required_room_id])
    required_room_type = db.Column(db.String(50), nullable=True)  # Lab, Dekanlik, Diger
    special_note = db.Column(db.String(200), nullable=True)

class Room(db.Model):
    __tablename__ = "rooms"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), nullable=False)
    block = db.Column(db.String(20), nullable=True)
    room_type = db.Column(db.String(50), nullable=True)  # Lab, Amfi, Dekanlik, Diger
    capacity = db.Column(db.Integer, nullable=False, default=0)
    is_suitable = db.Column(db.Boolean, nullable=False, default=True)
    near_info = db.Column(db.String(200), nullable=True)  # opsiyonel

class TeacherAvailability(db.Model):
    __tablename__ = "teacher_availability"
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    teacher = db.relationship("User", foreign_keys=[teacher_id])
    day = db.Column(db.String(20), nullable=False)  # Pazartesi...
    # If no rows exist for teacher => free all days (default)

class Enrollment(db.Model):
    __tablename__ = "enrollments"
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    course = db.relationship("Course", foreign_keys=[course_id])
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    student = db.relationship("User", foreign_keys=[student_id])

# ---- Exam schedule ----

class Exam(db.Model):
    __tablename__ = "exams"
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    course = db.relationship("Course", foreign_keys=[course_id])

    day = db.Column(db.String(20), nullable=False)
    start_time = db.Column(db.String(5), nullable=False)  # HH:MM
    duration = db.Column(db.Integer, nullable=False)      # minutes
    exam_type = db.Column(db.String(50), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    department = db.relationship("Department", foreign_keys=[department_id])

class ExamRoom(db.Model):
    __tablename__ = "exam_rooms"
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id"), nullable=False)
    exam = db.relationship("Exam", foreign_keys=[exam_id], backref="exam_rooms")
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id"), nullable=False)
    room = db.relationship("Room", foreign_keys=[room_id])
