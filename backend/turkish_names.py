from .extensions import db
from .models import User, Enrollment
import random

FIRST = [
    "Ahmet","Mehmet","Mustafa","Ali","Hüseyin","Hasan","İbrahim","Osman","Yusuf","Murat",
    "Emre","Burak","Serkan","Kaan","Cem","Can","Eren","Furkan","Oğuz","Umut",
    "Ayşe","Fatma","Emine","Hatice","Zeynep","Elif","Merve","Esra","Seda","Buse",
    "Gizem","Sude","İrem","Ceren","Tuğba","Rabia","Hacer","Derya","Melisa","Ece"
]
LAST = [
    "Yılmaz","Kaya","Demir","Şahin","Çelik","Yıldız","Aydın","Öztürk","Arslan","Doğan",
    "Kılıç","Aslan","Koç","Kurt","Özdemir","Polat","Aksoy","Güneş","Bulut","Taş",
    "Kara","Çınar","Kaplan","Sarı","Eren","Uçar","Erdoğan","Yalçın","Keskin","Özkan"
]

def _unique_email(i, dept_id, course_id):
    return f"ogr{dept_id}_{course_id}_{i}@uni.com"

def generate_students_for_course(dept_id: int, course_id: int, count: int):
    # Create (or reuse) students and enroll them to the course
    created = 0
    for i in range(1, count + 1):
        email = _unique_email(i, dept_id, course_id)
        u = User.query.filter_by(email=email).first()
        if not u:
            full_name = f"{random.choice(FIRST)} {random.choice(LAST)}"
            u = User(full_name=full_name, email=email, role="student", department_id=dept_id)
            u.set_password("1234")
            db.session.add(u)
            db.session.flush()
            created += 1

        # Enrollment
        exists = Enrollment.query.filter_by(course_id=course_id, student_id=u.id).first()
        if not exists:
            db.session.add(Enrollment(course_id=course_id, student_id=u.id))

    db.session.commit()
    return created
