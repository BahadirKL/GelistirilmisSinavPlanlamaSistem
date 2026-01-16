import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd
from sqlalchemy import func, inspect, Table, MetaData, select, or_

from backend import create_app
from backend.extensions import db
from backend.models import Course, Department, Enrollment, Room, User

DEFAULT_EXCEL_DIR = Path(__file__).resolve().parents[1] / "excel"
ENGLISH_TABLES = {"rooms", "courses", "enrollments", "users"}
TURKISH_TABLES = {"derslikler", "dersler", "ders_ogrenci", "ogrenciler"}

def _slug(value):
    if value is None:
        return ""
    text = str(value)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower()
    return text.replace("ı", "i")

def _read_excel(path):
    engine = "xlrd" if path.suffix.lower() == ".xls" else "openpyxl"
    return pd.read_excel(path, engine=engine, dtype=str, keep_default_na=False)

def _pick_col(columns, *hints):
    for col in columns:
        name = _slug(col)
        if all(hint in name for hint in hints):
            return col
    return None

def _pick_col_index(values, *hints):
    for idx, value in enumerate(values):
        name = _slug(value)
        if all(hint in name for hint in hints):
            return idx
    return None

def _pick_db_col(table, *hints):
    for col in table.columns:
        name = _slug(col.name)
        if all(hint in name for hint in hints):
            return col
    return None

def _pick_pk_col(table):
    cols = list(table.primary_key.columns)
    if cols:
        return cols[0]
    if not table.columns:
        return None
    return _pick_db_col(table, "id") or list(table.columns)[0]

def _pick_first_name_db_col(table):
    for col in table.columns:
        name = _slug(col.name)
        if "ad" in name and "soy" not in name:
            return col
    return None

def _pick_full_name_db_col(table):
    return _pick_db_col(table, "ad", "soyad") or _pick_db_col(table, "isim", "soyisim")

def _table_exists(engine, name):
    return name in inspect(engine).get_table_names()

def _clean_text(value):
    if value is None:
        return ""
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return ""
    return text

def _normalize_room_name(value):
    text = _clean_text(value)
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.strip().upper()

def _default_room_capacity(name):
    if name.startswith("AMFI"):
        return 120
    if name.startswith("K"):
        return 30
    return 40

def _clean_student_no(value):
    text = _clean_text(value)
    if not text:
        return ""
    if re.match(r"^\d+\.0$", text):
        text = text[:-2]
    return text

def _parse_int(value):
    text = _clean_text(value)
    if not text:
        return 0
    try:
        return int(float(text))
    except ValueError:
        return 0

def _parse_bool(value):
    text = _slug(value)
    return text in {"1", "true", "evet", "yes", "uygun", "aktif"}

def _find_header_row(df):
    for idx in range(len(df)):
        row = df.iloc[idx]
        labels = [_slug(val) for val in row.values]
        has_student_no = any("ogrenci" in label and ("no" in label or "numara" in label) for label in labels)
        has_name = any(("ad" in label and "soy" in label) or ("isim" in label and "soy") for label in labels)
        if has_student_no and has_name:
            return idx, labels
    return None, None

def _parse_student_rows(df):
    cols = list(df.columns)
    student_no_col = _pick_col(cols, "ogrenci", "no") or _pick_col(cols, "ogrenci", "numara")
    full_name_col = _pick_col(cols, "ad", "soyad") or _pick_col(cols, "isim", "soyisim")

    first_name_col = None
    for col in cols:
        name = _slug(col)
        if "ad" in name and "soy" not in name:
            first_name_col = col
            break
    last_name_col = _pick_col(cols, "soyad") or _pick_col(cols, "soyisim")

    header_idx, header_labels = (None, None)
    if not student_no_col or not (full_name_col or first_name_col or last_name_col):
        header_idx, header_labels = _find_header_row(df)

    student_no_idx = _pick_col_index(header_labels, "ogrenci", "no") if header_labels else None
    full_name_idx = _pick_col_index(header_labels, "ad", "soyad") if header_labels else None
    if full_name_idx is None and header_labels:
        full_name_idx = _pick_col_index(header_labels, "isim", "soyisim")
    first_name_idx = None
    if header_labels:
        for idx, label in enumerate(header_labels):
            if "ad" in label and "soy" not in label:
                first_name_idx = idx
                break
    last_name_idx = _pick_col_index(header_labels, "soyad") if header_labels else None

    rows = []
    start_idx = (header_idx + 1) if header_idx is not None else 0

    def _looks_like_student_no(text):
        return text.isdigit() and len(text) >= 6

    for _, row in df.iloc[start_idx:].iterrows():
        student_no = ""
        full_name = ""
        first_name = ""
        last_name = ""
        name_start_index = None

        if student_no_idx is not None:
            student_no = _clean_student_no(row.iloc[student_no_idx])
        elif student_no_col:
            student_no = _clean_student_no(row.get(student_no_col))
        else:
            candidate = _clean_student_no(row.iloc[0]) if len(row) >= 1 else ""
            if candidate and _looks_like_student_no(candidate):
                student_no = candidate
                name_start_index = 1
            elif len(row) >= 2:
                student_no = _clean_student_no(row.iloc[1])
                name_start_index = 2

        if full_name_idx is not None:
            full_name = _clean_text(row.iloc[full_name_idx])
        elif full_name_col:
            full_name = _clean_text(row.get(full_name_col))
        elif first_name_idx is not None or last_name_idx is not None:
            first_name = _clean_text(row.iloc[first_name_idx]) if first_name_idx is not None else ""
            last_name = _clean_text(row.iloc[last_name_idx]) if last_name_idx is not None else ""
            full_name = f"{first_name} {last_name}".strip()
        elif first_name_col or last_name_col:
            first_name = _clean_text(row.get(first_name_col)) if first_name_col else ""
            last_name = _clean_text(row.get(last_name_col)) if last_name_col else ""
            full_name = f"{first_name} {last_name}".strip()
        elif name_start_index is not None:
            if len(row) > name_start_index + 1:
                first_name = _clean_text(row.iloc[name_start_index])
                last_name = _clean_text(row.iloc[name_start_index + 1])
                full_name = f"{first_name} {last_name}".strip()
            elif len(row) > name_start_index:
                full_name = _clean_text(row.iloc[name_start_index])

        if not student_no:
            for idx, cell in enumerate(row.values):
                candidate = _clean_student_no(cell)
                if not _looks_like_student_no(candidate):
                    continue
                student_no = candidate
                for name_cell in row.values[idx + 1:]:
                    name_candidate = _clean_text(name_cell)
                    if name_candidate and not _looks_like_student_no(name_candidate):
                        full_name = name_candidate
                        break
                break

        if not student_no:
            continue
        if not full_name:
            full_name = f"Ogrenci {student_no}"
        if not first_name and not last_name:
            parts = full_name.split()
            if parts:
                first_name = parts[0]
                last_name = " ".join(parts[1:])

        rows.append((student_no, full_name, first_name, last_name))

    return rows

def _get_or_create_student(student_no, full_name, dept_id):
    student_no = (student_no or "").strip()
    if not student_no:
        return None

    student = User.query.filter_by(student_no=student_no).first()
    if not student:
        email = f"{student_no}@uni.com"
        existing_email = User.query.filter_by(email=email).first()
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
    if dept_id and not student.department_id:
        student.department_id = dept_id
    if full_name and student.full_name != full_name:
        student.full_name = full_name
    if student.role != "student":
        student.role = "student"
    return student

def _extract_course_code(filename):
    match = re.search(r"\[([^\]]+)\]", filename)
    if not match:
        return ""
    return match.group(1).strip()

def _load_course_map(path):
    if not path or not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"Invalid course map JSON: {exc}")
        return {}
    if not isinstance(data, dict):
        print("Course map must be a JSON object.")
        return {}
    return data

def _find_course_by_code(code):
    if not code:
        return None
    code_lower = code.lower()

    course = Course.query.filter(Course.name == code).first()
    if course:
        return course

    course = Course.query.filter(func.lower(Course.name).like(f"%{code_lower}%")).first()
    if course:
        return course

    course = Course.query.filter(Course.program == code).first()
    if course:
        return course

    return Course.query.filter(func.lower(Course.program).like(f"%{code_lower}%")).first()

def _find_course_for_file(path, course_map):
    if path.name in course_map:
        return Course.query.get(int(course_map[path.name]))
    code = _extract_course_code(path.name)
    if code and code in course_map:
        return Course.query.get(int(course_map[code]))
    if code:
        return _find_course_by_code(code)
    return None

def _course_prefix(code):
    match = re.match(r"[A-Za-z]+", code or "")
    return match.group(0).lower() if match else ""

def _ensure_default_department():
    dept = Department.query.order_by(Department.id.asc()).first()
    if dept:
        return dept
    dept = Department(faculty="Genel", name="Genel")
    db.session.add(dept)
    db.session.flush()
    return dept

def _resolve_department_id(code, fallback_id=None):
    departments = Department.query.order_by(Department.id.asc()).all()
    if not departments:
        return _ensure_default_department().id

    if fallback_id:
        fallback = next((d for d in departments if d.id == fallback_id), None)
        if fallback:
            return fallback.id

    prefix = _course_prefix(code)
    keyword_map = {
        "blm": "bilgisayar",
        "yzm": "yazilim",
        "mat": "matematik",
    }
    keyword = keyword_map.get(prefix)
    if keyword:
        for dept in departments:
            if keyword in _slug(dept.name):
                return dept.id

    return departments[0].id

def _get_or_create_course_by_code(code, default_dept_id=None):
    if not code:
        return None

    course = _find_course_by_code(code)
    if course:
        return course

    dept_id = _resolve_department_id(code, fallback_id=default_dept_id)
    course = Course(name=code, department_id=dept_id)
    db.session.add(course)
    db.session.flush()
    return course

def import_class_list(path, course, replace=False):
    df = _read_excel(path)
    rows = _parse_student_rows(df)

    if replace:
        Enrollment.query.filter_by(course_id=course.id).delete(synchronize_session=False)

    seen = set()
    imported = 0

    for student_no, full_name, _, _ in rows:
        if student_no in seen:
            continue
        seen.add(student_no)

        student = _get_or_create_student(student_no, full_name, course.department_id)
        if not student:
            continue

        exists = Enrollment.query.filter_by(course_id=course.id, student_id=student.id).first()
        if not exists:
            db.session.add(Enrollment(course_id=course.id, student_id=student.id))
            imported += 1

    total_count = None
    if seen:
        total_count = db.session.query(Enrollment.student_id).filter_by(course_id=course.id).distinct().count()
        course.student_count = total_count

    db.session.commit()
    return imported, total_count or 0

def import_room_capacities(path):
    df = _read_excel(path)
    cols = list(df.columns)
    name_col = _pick_col(cols, "derslik") or _pick_col(cols, "oda")
    capacity_col = _pick_col(cols, "kapasite")
    suitable_col = _pick_col(cols, "uygun") or _pick_col(cols, "sinav")

    if not name_col and cols:
        name_col = cols[0]
    if not capacity_col and len(cols) > 1:
        capacity_col = cols[1]

    if not name_col:
        print(f"Room name column not found in {path.name}")
        return 0, 0

    created = 0
    updated = 0

    for _, row in df.iterrows():
        name = _clean_text(row.get(name_col))
        if not name:
            continue

        capacity = _parse_int(row.get(capacity_col)) if capacity_col else 0
        is_suitable = _parse_bool(row.get(suitable_col)) if suitable_col else True

        room = Room.query.filter_by(name=name).first()
        if not room:
            room = Room(name=name, capacity=capacity, is_suitable=is_suitable)
            db.session.add(room)
            created += 1
        else:
            room.capacity = capacity
            room.is_suitable = is_suitable
            updated += 1

    db.session.commit()
    return created, updated

def import_room_neighbors_list(path, replace=False):
    df = _read_excel(path)
    cols = list(df.columns)
    name_col = _pick_col(cols, "derslik")
    near_col = _pick_col(cols, "yakin", "derslik") or _pick_col(cols, "yakinlik")
    block_col = _pick_col(cols, "blok") or _pick_col(cols, "block")

    if not name_col or not near_col:
        return None

    rooms_by_name = {r.name: r for r in Room.query.all()}
    created = 0
    updated = 0

    for _, row in df.iterrows():
        name = _normalize_room_name(row.get(name_col))
        if not name:
            continue

        block = _clean_text(row.get(block_col)) if block_col else ""
        block = block.strip()

        near_raw = _clean_text(row.get(near_col))
        neighbors = []
        if near_raw:
            for item in near_raw.split(","):
                neighbor = _normalize_room_name(item)
                if neighbor:
                    neighbors.append(neighbor)

        room = rooms_by_name.get(name)
        if not room:
            room = Room(name=name, block=block or None, capacity=_default_room_capacity(name), is_suitable=True)
            rooms_by_name[name] = room
            db.session.add(room)
            created += 1
        else:
            if block and room.block != block:
                room.block = block
                updated += 1
            if room.capacity is None or room.capacity <= 0:
                room.capacity = _default_room_capacity(name)
                updated += 1

        if neighbors:
            near_set = set(neighbors)
            if not replace and room.near_info:
                existing = {n.strip() for n in room.near_info.split(",") if n.strip()}
                near_set |= existing
            room.near_info = ",".join(sorted(near_set))
            updated += 1

        for neighbor in neighbors:
            neighbor_room = rooms_by_name.get(neighbor)
            if not neighbor_room:
                neighbor_room = Room(name=neighbor, capacity=_default_room_capacity(neighbor), is_suitable=True)
                rooms_by_name[neighbor] = neighbor_room
                db.session.add(neighbor_room)
                created += 1
            elif neighbor_room.capacity is None or neighbor_room.capacity <= 0:
                neighbor_room.capacity = _default_room_capacity(neighbor)
                updated += 1

    db.session.commit()
    return created, updated

def import_room_proximity(path, replace=False):
    df = _read_excel(path)
    cols = list(df.columns)
    col1 = _pick_col(cols, "derslik1") or _pick_col(cols, "derslik", "1")
    col2 = _pick_col(cols, "derslik2") or _pick_col(cols, "derslik", "2")

    if not col1 or not col2:
        if len(cols) >= 2:
            col1, col2 = cols[0], cols[1]

    if not col1 or not col2:
        print(f"Room proximity columns not found in {path.name}")
        return 0

    neighbors = {}
    for _, row in df.iterrows():
        name1 = _normalize_room_name(row.get(col1))
        name2 = _normalize_room_name(row.get(col2))
        if not name1 or not name2:
            continue
        neighbors.setdefault(name1, set()).add(name2)
        neighbors.setdefault(name2, set()).add(name1)

    updated = 0
    for name, near_set in neighbors.items():
        room = Room.query.filter_by(name=name).first()
        if not room:
            room = Room(name=name, capacity=_default_room_capacity(name), is_suitable=True)
            db.session.add(room)
            db.session.flush()
        else:
            if room.capacity is None or room.capacity <= 0:
                room.capacity = _default_room_capacity(name)
                updated += 1

        existing = set()
        if not replace and room.near_info:
            existing = {n.strip() for n in room.near_info.split(",") if n.strip()}

        merged = sorted(existing | near_set)
        room.near_info = ",".join(merged)
        updated += 1

    db.session.commit()
    return updated

def _get_table(engine, name):
    if not _table_exists(engine, name):
        return None
    metadata = MetaData()
    return Table(name, metadata, autoload_with=engine)

def _pick_student_no_db_col(table):
    return _pick_db_col(table, "ogrenci", "no") or _pick_db_col(table, "ogrenci", "numara") or _pick_db_col(table, "numara")

def _pick_last_name_db_col(table):
    return _pick_db_col(table, "soyad") or _pick_db_col(table, "soy", "ad")

def _pick_course_name_db_col(table):
    return _pick_db_col(table, "ders", "adi") or _pick_db_col(table, "ad") or _pick_db_col(table, "isim")

def _pick_course_program_db_col(table):
    return _pick_db_col(table, "program")

def _pick_course_code_db_col(table):
    return _pick_db_col(table, "kod") or _pick_db_col(table, "kodu")

def _pick_course_student_count_db_col(table):
    return _pick_db_col(table, "ogrenci", "sayi") or _pick_db_col(table, "ogrenci", "sayisi")

def _get_course_row_by_id(table, course_id, id_col):
    if table is None or id_col is None:
        return None
    return db.session.execute(select(table).where(id_col == course_id)).mappings().first()

def _find_course_by_code_tr(table, code):
    if table is None or not code:
        return None
    code_lower = code.lower()
    name_col = _pick_course_name_db_col(table)
    program_col = _pick_course_program_db_col(table)
    code_col = _pick_course_code_db_col(table)

    if code_col is not None:
        row = db.session.execute(select(table).where(code_col == code)).mappings().first()
        if row:
            return row
    if name_col is not None:
        row = db.session.execute(select(table).where(func.lower(name_col).like(f"%{code_lower}%"))).mappings().first()
        if row:
            return row
    if program_col is not None:
        row = db.session.execute(select(table).where(func.lower(program_col).like(f"%{code_lower}%"))).mappings().first()
        if row:
            return row
    return None

def _find_course_row_tr(table, path, course_map):
    id_col = _pick_pk_col(table)
    if id_col is None:
        return None
    if path.name in course_map:
        return _get_course_row_by_id(table, int(course_map[path.name]), id_col)
    code = _extract_course_code(path.name)
    if code and code in course_map:
        return _get_course_row_by_id(table, int(course_map[code]), id_col)
    if not code:
        return None
    return _find_course_by_code_tr(table, code)

def import_class_list_tr(path, course_row, course_table, join_table, student_table, replace=False):
    if not course_row:
        return 0, 0

    course_id_col = _pick_pk_col(course_table)
    if course_id_col is None:
        print("Course id column not found.")
        return 0, 0

    join_course_col = _pick_db_col(join_table, "ders", "id") or _pick_db_col(join_table, "ders")
    join_student_col = _pick_db_col(join_table, "ogrenci", "id") or _pick_db_col(join_table, "ogrenci")
    student_id_col = _pick_pk_col(student_table) or _pick_db_col(student_table, "ogrenci", "id")
    student_no_col = _pick_student_no_db_col(student_table)
    full_name_col = _pick_full_name_db_col(student_table)
    first_name_col = _pick_first_name_db_col(student_table)
    last_name_col = _pick_last_name_db_col(student_table)

    if (
        join_course_col is None
        or join_student_col is None
        or student_id_col is None
        or student_no_col is None
    ):
        print("Required student/course columns not found.")
        return 0, 0

    course_id = course_row[course_id_col.name]

    if replace:
        db.session.execute(join_table.delete().where(join_course_col == course_id))

    df = _read_excel(path)
    rows = _parse_student_rows(df)
    seen = set()
    imported = 0

    for student_no, full_name, first_name, last_name in rows:
        if student_no in seen:
            continue
        seen.add(student_no)

        existing = db.session.execute(
            select(student_id_col).where(student_no_col == student_no)
        ).first()

        if existing:
            student_id = existing[0]
        else:
            payload = {student_no_col.name: student_no}
            if full_name_col is not None:
                payload[full_name_col.name] = full_name
            else:
                if first_name_col is not None:
                    payload[first_name_col.name] = first_name
                if last_name_col is not None:
                    payload[last_name_col.name] = last_name

            result = db.session.execute(student_table.insert().values(**payload))
            student_id = result.lastrowid
            if not student_id:
                existing = db.session.execute(
                    select(student_id_col).where(student_no_col == student_no)
                ).first()
                student_id = existing[0] if existing else None

        if not student_id:
            continue

        exists = db.session.execute(
            select(join_table).where(
                (join_course_col == course_id) & (join_student_col == student_id)
            ).limit(1)
        ).first()
        if not exists:
            db.session.execute(
                join_table.insert().values({
                    join_course_col.name: course_id,
                    join_student_col.name: student_id
                })
            )
            imported += 1

    count_col = _pick_course_student_count_db_col(course_table)
    total_count = None
    if count_col is not None:
        total_count = db.session.execute(
            select(func.count(func.distinct(join_student_col))).where(join_course_col == course_id)
        ).scalar()
        db.session.execute(
            course_table.update().where(course_id_col == course_id).values({count_col.name: total_count})
        )

    db.session.commit()
    return imported, total_count or 0

def import_room_capacities_tr(path, room_table):
    if room_table is None:
        print("Room table not found.")
        return 0, 0

    df = _read_excel(path)
    cols = list(df.columns)
    name_col = _pick_col(cols, "derslik") or _pick_col(cols, "oda")
    capacity_col = _pick_col(cols, "kapasite")
    suitable_col = _pick_col(cols, "uygun") or _pick_col(cols, "sinav")

    if not name_col and cols:
        name_col = cols[0]
    if not capacity_col and len(cols) > 1:
        capacity_col = cols[1]

    room_name_col = _pick_db_col(room_table, "derslik", "adi") or _pick_db_col(room_table, "derslik") \
        or _pick_db_col(room_table, "ad") or _pick_db_col(room_table, "oda")
    room_capacity_col = _pick_db_col(room_table, "kapasite") or _pick_db_col(room_table, "kap")
    room_suitable_col = _pick_db_col(room_table, "uygun") or _pick_db_col(room_table, "sinav")

    if room_name_col is None:
        print(f"Room name column not found in {room_table.name}")
        return 0, 0

    created = 0
    updated = 0

    for _, row in df.iterrows():
        name = _clean_text(row.get(name_col))
        if not name:
            continue

        capacity = _parse_int(row.get(capacity_col)) if capacity_col else 0
        is_suitable = _parse_bool(row.get(suitable_col)) if suitable_col else True

        existing = db.session.execute(
            select(room_table).where(room_name_col == name)
        ).mappings().first()

        if not existing:
            payload = {room_name_col.name: name}
            if room_capacity_col is not None:
                payload[room_capacity_col.name] = capacity
            if room_suitable_col is not None:
                payload[room_suitable_col.name] = is_suitable
            db.session.execute(room_table.insert().values(**payload))
            created += 1
        else:
            values = {}
            if room_capacity_col is not None:
                values[room_capacity_col.name] = capacity
            if room_suitable_col is not None:
                values[room_suitable_col.name] = is_suitable
            if values:
                db.session.execute(
                    room_table.update().where(room_name_col == name).values(values)
                )
            updated += 1

    db.session.commit()
    return created, updated

def import_room_proximity_tr(path, proximity_table, replace=False):
    if proximity_table is None:
        print("Proximity table not found.")
        return 0

    if replace:
        db.session.execute(proximity_table.delete())

    df = _read_excel(path)
    cols = list(df.columns)
    col1 = _pick_col(cols, "derslik1") or _pick_col(cols, "derslik", "1")
    col2 = _pick_col(cols, "derslik2") or _pick_col(cols, "derslik", "2")
    level_col = _pick_col(cols, "yakinlik") or _pick_col(cols, "seviye")

    if not col1 or not col2:
        if len(cols) >= 2:
            col1, col2 = cols[0], cols[1]

    if not col1 or not col2:
        print(f"Room proximity columns not found in {path.name}")
        return 0

    db_col1 = _pick_db_col(proximity_table, "derslik1") or _pick_db_col(proximity_table, "derslik", "1")
    db_col2 = _pick_db_col(proximity_table, "derslik2") or _pick_db_col(proximity_table, "derslik", "2")
    db_level_col = _pick_db_col(proximity_table, "yakinlik") or _pick_db_col(proximity_table, "seviye")

    if db_col1 is None or db_col2 is None:
        print("Room proximity table columns not found.")
        return 0

    inserted = 0

    for _, row in df.iterrows():
        name1 = _clean_text(row.get(col1))
        name2 = _clean_text(row.get(col2))
        if not name1 or not name2:
            continue
        level = _parse_int(row.get(level_col)) if level_col else 0

        exists = db.session.execute(
            select(proximity_table).where(
                or_(
                    (db_col1 == name1) & (db_col2 == name2),
                    (db_col1 == name2) & (db_col2 == name1),
                )
            ).limit(1)
        ).first()
        if exists:
            continue

        payload = {db_col1.name: name1, db_col2.name: name2}
        if db_level_col is not None:
            payload[db_level_col.name] = level
        db.session.execute(proximity_table.insert().values(**payload))
        inserted += 1

    db.session.commit()
    return inserted

def _collect_excel_files(excel_dir):
    class_files = []
    capacity_files = []
    proximity_files = []

    for path in excel_dir.iterdir():
        if not path.is_file():
            continue
        slug = _slug(path.name)
        if path.suffix.lower() == ".xls" and "siniflistesi" in slug:
            class_files.append(path)
        elif path.suffix.lower() == ".xlsx" and "kapasite" in slug:
            capacity_files.append(path)
        elif path.suffix.lower() == ".xlsx" and "yakinlik" in slug:
            proximity_files.append(path)

    return sorted(class_files), sorted(capacity_files), sorted(proximity_files)

def run():
    parser = argparse.ArgumentParser(description="Import Excel files into the database.")
    parser.add_argument("--excel-dir", default=str(DEFAULT_EXCEL_DIR), help="Excel folder path.")
    parser.add_argument("--course-map", default="", help="JSON map: course code or filename -> course_id.")
    parser.add_argument("--schema", default="auto", choices=["auto", "english", "turkish"], help="DB schema mode.")
    parser.add_argument("--skip-students", action="store_true", help="Skip class list imports.")
    parser.add_argument("--skip-rooms", action="store_true", help="Skip room capacity imports.")
    parser.add_argument("--skip-proximity", action="store_true", help="Skip room proximity imports.")
    parser.add_argument("--replace-enrollments", action="store_true", help="Replace enrollments for each course.")
    parser.add_argument("--replace-proximity", action="store_true", help="Replace near_info values.")
    parser.add_argument("--create-missing-courses", action="store_true", help="Create courses for Excel files if missing.")
    parser.add_argument("--default-department-id", type=int, default=0, help="Department id for new courses (0=auto).")
    args = parser.parse_args()

    excel_dir = Path(args.excel_dir)
    if not excel_dir.exists():
        print(f"Excel directory not found: {excel_dir}")
        sys.exit(1)

    class_files, capacity_files, proximity_files = _collect_excel_files(excel_dir)
    if not class_files and not capacity_files and not proximity_files:
        print("No Excel files found.")
        return

    course_map = _load_course_map(Path(args.course_map)) if args.course_map else {}

    app = create_app()
    with app.app_context():
        schema = args.schema
        tables = set(inspect(db.engine).get_table_names())
        if schema == "auto":
            if ENGLISH_TABLES.issubset(tables):
                schema = "english"
            elif TURKISH_TABLES.issubset(tables):
                schema = "turkish"
            else:
                print("Schema could not be detected. Use --schema english or --schema turkish.")
                return

        if schema == "english" and not ENGLISH_TABLES.issubset(tables):
            if TURKISH_TABLES.issubset(tables):
                print("English tables missing, switching to Turkish schema.")
                schema = "turkish"
            else:
                print("English tables missing. Use --schema turkish if you created Turkish tables.")
                return
        elif schema == "turkish" and not TURKISH_TABLES.issubset(tables):
            print("Turkish tables missing. Use --schema english if you created English tables.")
            return

        print(f"Using schema: {schema}")

        if schema == "english":
            default_dept_id = args.default_department_id or None
            if not args.skip_rooms:
                for path in capacity_files:
                    created, updated = import_room_capacities(path)
                    print(f"Room capacities: {path.name} -> created {created}, updated {updated}")

            if not args.skip_proximity:
                for path in proximity_files:
                    result = import_room_neighbors_list(path, replace=args.replace_proximity)
                    if result is None:
                        updated = import_room_proximity(path, replace=args.replace_proximity)
                        print(f"Room proximity: {path.name} -> updated {updated}")
                    else:
                        created, updated = result
                        print(f"Room proximity: {path.name} -> created {created}, updated {updated}")

            if not args.skip_students:
                for path in class_files:
                    course = _find_course_for_file(path, course_map)
                    if not course:
                        code = _extract_course_code(path.name)
                        if args.create_missing_courses:
                            course = _get_or_create_course_by_code(code, default_dept_id)
                            if course:
                                print(f"Created course {course.id} for code {code}")
                        if not course:
                            print(f"Skip {path.name}: course not found (code={code})")
                            continue
                    imported, total = import_class_list(path, course, replace=args.replace_enrollments)
                    print(f"Class list: {path.name} -> course {course.id} ({course.name}) imported {imported}, total {total}")
        else:
            dersler = _get_table(db.engine, "dersler")
            ogrenciler = _get_table(db.engine, "ogrenciler")
            ders_ogrenci = _get_table(db.engine, "ders_ogrenci")
            derslikler = _get_table(db.engine, "derslikler")
            derslik_yakinlik = _get_table(db.engine, "derslik_yakinlik")

            if dersler is None or ogrenciler is None or ders_ogrenci is None:
                print("Required tables missing for Turkish schema.")
                return

            if not args.skip_rooms and derslikler is not None:
                for path in capacity_files:
                    created, updated = import_room_capacities_tr(path, derslikler)
                    print(f"Room capacities: {path.name} -> created {created}, updated {updated}")

            if not args.skip_proximity and derslik_yakinlik is not None:
                for path in proximity_files:
                    inserted = import_room_proximity_tr(path, derslik_yakinlik, replace=args.replace_proximity)
                    print(f"Room proximity: {path.name} -> inserted {inserted}")

            if not args.skip_students:
                for path in class_files:
                    course_row = _find_course_row_tr(dersler, path, course_map)
                    if not course_row:
                        code = _extract_course_code(path.name)
                        print(f"Skip {path.name}: course not found (code={code})")
                        continue
                    imported, total = import_class_list_tr(
                        path,
                        course_row,
                        dersler,
                        ders_ogrenci,
                        ogrenciler,
                        replace=args.replace_enrollments
                    )
                    course_id_col = _pick_pk_col(dersler)
                    course_name_col = _pick_course_name_db_col(dersler)
                    course_id = course_row[course_id_col.name] if course_id_col is not None else "?"
                    course_name = course_row.get(course_name_col.name, "") if course_name_col is not None else ""
                    print(f"Class list: {path.name} -> course {course_id} ({course_name}) imported {imported}, total {total}")

if __name__ == "__main__":
    run()
