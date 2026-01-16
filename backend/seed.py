from backend import create_app
from backend.extensions import db
from backend.models import Department, User, Room, Course
from backend.turkish_names import generate_students_for_course

def ensure_user(full_name, email, password, role, dept_id=None):
    email = email.strip().lower()
    u = User.query.filter_by(email=email).first()
    if not u:
        u = User(full_name=full_name, email=email, role=role, department_id=dept_id)
        u.set_password(password)
        db.session.add(u)
        db.session.flush()
    return u

ROOM_SEED = [
    {"block": "M", "name": "M101", "near": "S101,M201,M301,S201,S202"},
    {"block": "M", "name": "M201", "near": "M301,M101,S201,S202"},
    {"block": "M", "name": "M301", "near": "M201,M101,S201,S202"},
    {"block": "S", "name": "S101", "near": "M101,S201,S202,M201,M301"},
    {"block": "S", "name": "S201", "near": "S101,S202,M201,M301"},
    {"block": "S", "name": "S202", "near": "S101,S201,M201,M301"},
    {"block": "K", "name": "K001", "near": "K002,AMFIA,AMFIB"},
    {"block": "K", "name": "K002", "near": "K001,AMFIA,AMFIB"},
    {"block": "D", "name": "D101", "near": "D102,D103,D104,D201,D202"},
    {"block": "D", "name": "D102", "near": "D101,D103,D104,D201,D202"},
    {"block": "D", "name": "D103", "near": "D101,D102,D104,D201,D202"},
    {"block": "D", "name": "D201", "near": "D202,D101,D103,D104,D102,D301,D302"},
    {"block": "D", "name": "D202", "near": "D201,D101,D103,D104,D102,D301,D302"},
    {"block": "D", "name": "D301", "near": "D201,D202,D302"},
    {"block": "D", "name": "D302", "near": "D201,D202,D301"},
    {"block": "D", "name": "D401", "near": "D301,D302,D403,D402"},
    {"block": "D", "name": "D402", "near": "D301,D302,D403,D401"},
    {"block": "D", "name": "D403", "near": "D301,D302,D402,D401"},
    {"block": "E", "name": "E101", "near": "E102,D201,D202"},
    {"block": "E", "name": "E102", "near": "E101,D201,D202"},
    {"block": "A", "name": "AMFIA", "near": "AMFIB,K001,K002"},
    {"block": "A", "name": "AMFIB", "near": "AMFIA,K001,K002"},
]

def _room_capacity(name):
    if name.startswith("AMFI"):
        return 120
    if name.startswith("K"):
        return 30
    return 40

def run():
    app = create_app()
    with app.app_context():
        db.create_all()
        if Department.query.count() == 0:
            db.session.add_all([
                Department(faculty="Mühendislik Fakültesi", name="Yazılım Mühendisliği"),
                Department(faculty="Mühendislik Fakültesi", name="Bilgisayar Mühendisliği"),
                Department(faculty="İİBF", name="İşletme"),
            ])
            db.session.commit()

        depts = Department.query.order_by(Department.id.asc()).all()
        yazilim = depts[0]

        ensure_user("Sistem Admin", "admin@uni.com", "1234", "admin", None)
        ensure_user("Bölüm Yetkilisi", "dept@uni.com", "1234", "dept", yazilim.id)
        t1 = ensure_user("Dr. Öğr. Üyesi Selim Yıldız", "selim.yildiz@uni.com", "1234", "teacher", yazilim.id)
        t2 = ensure_user("Doç. Dr. Ayşe Demir", "ayse.demir@uni.com", "1234", "teacher", yazilim.id)

        if Room.query.count() == 0:
            rooms = []
            for item in ROOM_SEED:
                name = item["name"]
                room_type = "Amfi" if name.startswith("AMFI") else "Derslik"
                rooms.append(Room(
                    name=name,
                    block=item["block"],
                    room_type=room_type,
                    capacity=_room_capacity(name),
                    is_suitable=True,
                    near_info=item["near"]
                ))
            db.session.add_all(rooms)
            db.session.commit()

        if Course.query.count() == 0:
            c1 = Course(name="Algoritmalar", program="Yazilim Muhendisligi", department_id=yazilim.id, teacher_id=t1.id,
                        student_count=75, exam_duration=60, exam_type="yazili", has_exam=True)
            c2 = Course(name="Veri Yapilari", program="Yazilim Muhendisligi", department_id=yazilim.id, teacher_id=t2.id,
                        student_count=55, exam_duration=90, exam_type="uygulama", has_exam=True)
            c3 = Course(name="Proje Yonetimi", program="Yazilim Muhendisligi", department_id=yazilim.id, teacher_id=t1.id,
                        student_count=40, exam_duration=120, exam_type="proje", has_exam=True)
            db.session.add_all([c1, c2, c3])
            db.session.commit()

            generate_students_for_course(yazilim.id, c1.id, c1.student_count)
            generate_students_for_course(yazilim.id, c2.id, c2.student_count)
            generate_students_for_course(yazilim.id, c3.id, c3.student_count)

        db.session.commit()
        print("Seed OK.")
        print("Admin: admin@uni.com / 1234")
        print("Dept : dept@uni.com / 1234")
        print("Teacher: selim.yildiz@uni.com / 1234")
        print("Student örnek: ogr1_1_1@uni.com / 1234 (oluşturulanlardan biri)")

if __name__ == "__main__":
    run()
