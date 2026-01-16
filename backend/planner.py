import math
import random
from .extensions import db
from .models import Course, Room, Exam, ExamRoom, Enrollment, TeacherAvailability

DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma"]
START_MIN = 9 * 60
END_MIN = 18 * 60
STEP = 30  # minutes per block

def minutes_to_hhmm(m):
    hh = m // 60
    mm = m % 60
    return f"{hh:02d}:{mm:02d}"

def blocks_for(duration):
    return max(1, math.ceil(duration / STEP))

def teacher_day_allowed(teacher_id, day):
    if not teacher_id:
        return True
    rows = TeacherAvailability.query.filter_by(teacher_id=teacher_id).all()
    if not rows:
        return True
    return any(r.day == day for r in rows)

def _room_is_free(room_id, day, start_min, needed_blocks, room_busy):
    base_index = (start_min - START_MIN) // STEP
    for b in range(needed_blocks):
        bi = base_index + b
        if (room_id, day, bi) in room_busy:
            return False
    return True

def _build_neighbor_map(rooms):
    room_by_name = {r.name.strip(): r for r in rooms}
    rooms_by_block = {}
    for r in rooms:
        if r.block:
            rooms_by_block.setdefault(r.block, []).append(r.id)

    neighbor_map = {}
    for r in rooms:
        neighbors = {r.id}
        if r.near_info:
            for name in r.near_info.split(","):
                name = name.strip()
                if not name:
                    continue
                match = room_by_name.get(name)
                if match:
                    neighbors.add(match.id)
        if r.block and r.block in rooms_by_block:
            neighbors.update(rooms_by_block[r.block])
        neighbor_map[r.id] = neighbors

    for rid, neighbors in list(neighbor_map.items()):
        for nid in neighbors:
            neighbor_map.setdefault(nid, set()).add(rid)
    return neighbor_map

def _eligible_rooms_for_course(course, rooms):
    if course.required_room_id:
        return rooms
    if course.required_room_type:
        required_type = course.required_room_type.strip().lower()
        return [r for r in rooms if (r.room_type or "").strip().lower() == required_type]
    return rooms

def _pick_rooms(course, target_count, eligible_rooms, neighbor_map, day, start_min, needed_blocks, room_busy):
    target = max(target_count, 1)
    if course.required_room_id:
        primary = next((r for r in eligible_rooms if r.id == course.required_room_id), None)
        if not primary:
            return None
        primary_candidates = [primary]
    else:
        primary_candidates = list(eligible_rooms)
        random.shuffle(primary_candidates)

    for primary in primary_candidates:
        if not _room_is_free(primary.id, day, start_min, needed_blocks, room_busy):
            if course.required_room_id:
                return None
            continue

        if primary.capacity >= target:
            return [primary]

        pool_ids = neighbor_map.get(primary.id, {primary.id})
        pool = [r for r in eligible_rooms if r.id in pool_ids and r.id != primary.id]
        if not pool and not primary.near_info and not primary.block:
            # Fallback when no proximity data exists.
            pool = [r for r in eligible_rooms if r.id != primary.id]

        random.shuffle(pool)
        chosen = [primary]
        total_cap = primary.capacity
        for r in pool:
            if not _room_is_free(r.id, day, start_min, needed_blocks, room_busy):
                continue
            chosen.append(r)
            total_cap += r.capacity
            if total_cap >= target:
                return chosen

    return None

def plan_exams():
    courses = Course.query.filter_by(has_exam=True).all()
    enrolls = Enrollment.query.all()
    students_by_course = {}
    for e in enrolls:
        students_by_course.setdefault(e.course_id, set()).add(e.student_id)

    def _course_size(course):
        return len(students_by_course.get(course.id, [])) or course.student_count

    restricted_teachers = {
        tid for (tid,) in TeacherAvailability.query.with_entities(
            TeacherAvailability.teacher_id
        ).distinct().all()
    }

    def _has_special_constraints(course):
        if course.required_room_id or course.required_room_type:
            return True
        return bool(course.teacher_id and course.teacher_id in restricted_teachers)

    courses.sort(
        key=lambda c: (
            _course_size(c),
            c.exam_duration,
            1 if _has_special_constraints(c) else 0
        ),
        reverse=True
    )

    rooms = Room.query.filter_by(is_suitable=True).order_by(Room.capacity.desc()).all()
    if not rooms:
        return {"ok": False, "msg": "Uygun derslik yok.", "placed": 0, "total": len(courses)}

    neighbor_map = _build_neighbor_map(rooms)

    room_busy = set()
    teacher_busy = set()
    student_busy = set()

    placed = 0

    day_starts = []
    for day in DAYS:
        for start in range(START_MIN, END_MIN, STEP):
            day_starts.append((day, start))

    for c in courses:
        dur = c.exam_duration
        needed_blocks = blocks_for(dur)
        c_students = students_by_course.get(c.id, set())

        eligible_rooms = _eligible_rooms_for_course(c, rooms)
        if not eligible_rooms:
            continue

        assigned = None
        day_starts_shuffled = day_starts[:]
        random.shuffle(day_starts_shuffled)
        for (day, start_min) in day_starts_shuffled:
            end_min = start_min + needed_blocks * STEP
            if end_min > END_MIN:
                continue

            if not teacher_day_allowed(c.teacher_id, day):
                continue

            if c.teacher_id:
                conflict = False
                base_index = (start_min - START_MIN) // STEP
                for b in range(needed_blocks):
                    bi = base_index + b
                    if (c.teacher_id, day, bi) in teacher_busy:
                        conflict = True
                        break
                if conflict:
                    continue

            s_conflict = False
            base_index = (start_min - START_MIN) // STEP
            for sid in c_students:
                for b in range(needed_blocks):
                    bi = base_index + b
                    if (sid, day, bi) in student_busy:
                        s_conflict = True
                        break
                if s_conflict:
                    break
            if s_conflict:
                continue

            target_count = len(c_students) if c_students else c.student_count
            chosen = _pick_rooms(c, target_count, eligible_rooms, neighbor_map, day, start_min, needed_blocks, room_busy)
            if not chosen:
                continue

            assigned = (day, start_min, chosen)
            break

        if not assigned:
            continue

        day, start_min, chosen_rooms = assigned
        ex = Exam(
            course_id=c.id,
            day=day,
            start_time=minutes_to_hhmm(start_min),
            duration=c.exam_duration,
            exam_type=c.exam_type,
            department_id=c.department_id
        )
        db.session.add(ex)
        db.session.flush()

        for r in chosen_rooms:
            db.session.add(ExamRoom(exam_id=ex.id, room_id=r.id))
            base_index = (start_min - START_MIN) // STEP
            for b in range(needed_blocks):
                bi = base_index + b
                room_busy.add((r.id, day, bi))

        if c.teacher_id:
            base_index = (start_min - START_MIN) // STEP
            for b in range(needed_blocks):
                bi = base_index + b
                teacher_busy.add((c.teacher_id, day, bi))

        for sid in c_students:
            base_index = (start_min - START_MIN) // STEP
            for b in range(needed_blocks):
                bi = base_index + b
                student_busy.add((sid, day, bi))

        placed += 1

    db.session.commit()
    ok = placed == len(courses)
    msg = "Tum dersler yerlesti." if ok else "Bazi dersler yerlestirilemedi (slot/kapasite yetersiz)."
    return {"ok": ok, "msg": msg, "placed": placed, "total": len(courses)}
