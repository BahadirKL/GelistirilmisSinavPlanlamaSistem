from flask import Blueprint, request, Response, send_file, abort
from flask_login import current_user, login_required
from ..models import Exam, Course
import csv
from io import StringIO, BytesIO
from pathlib import Path
import reportlab
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from openpyxl import Workbook

exporting_bp = Blueprint("exporting", __name__, url_prefix="/export")

PDF_FONT_NAME = "Vera"
PDF_FONT_BOLD_NAME = "VeraBd"
PDF_FONT_PATH = Path(reportlab.__file__).resolve().parent / "fonts" / "Vera.ttf"
PDF_FONT_BOLD_PATH = Path(reportlab.__file__).resolve().parent / "fonts" / "VeraBd.ttf"

def _ensure_pdf_font_registered():
    if PDF_FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(PDF_FONT_NAME, str(PDF_FONT_PATH)))
    if PDF_FONT_BOLD_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(PDF_FONT_BOLD_NAME, str(PDF_FONT_BOLD_PATH)))

def _apply_role_filters(q, dept_id, program=None):
    # strict role filters
    if current_user.role == "dept" and current_user.department_id:
        q = q.filter_by(department_id=current_user.department_id)
    elif current_user.role == "teacher":
        # teacher/student exports are allowed but only within what they can see via schedule filters
        # easiest: block export for teacher/student to avoid confusion
        abort(403)

    if dept_id:
        q = q.filter_by(department_id=dept_id)
    if program:
        q = q.join(Course).filter(Course.program == program)
    return q

@exporting_bp.route("/csv")
@login_required
def export_csv():
    dept_id = request.args.get("dept_id", type=int)
    program = (request.args.get("program") or "").strip() or None
    q = _apply_role_filters(Exam.query, dept_id, program)
    exams = q.order_by(Exam.day.asc(), Exam.start_time.asc()).all()

    out = StringIO()
    w = csv.writer(out)
    w.writerow(["Fakulte", "Bolum", "Program", "Ders", "Gun", "Saat", "Sure", "Tur", "Derslikler"])
    for e in exams:
        rooms = ", ".join([er.room.name for er in e.exam_rooms]) if e.exam_rooms else "-"
        w.writerow([
            e.department.faculty,
            e.department.name,
            e.course.program or "",
            e.course.name,
            e.day,
            e.start_time,
            e.duration,
            e.exam_type,
            rooms
        ])

    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sinav_programi.csv"}
    )

@exporting_bp.route("/pdf")
@login_required
def export_pdf():
    dept_id = request.args.get("dept_id", type=int)
    program = (request.args.get("program") or "").strip() or None
    q = _apply_role_filters(Exam.query, dept_id, program)
    exams = q.order_by(Exam.day.asc(), Exam.start_time.asc()).all()

    _ensure_pdf_font_registered()
    buff = BytesIO()
    c = canvas.Canvas(buff, pagesize=landscape(A4))
    c.setFont(PDF_FONT_BOLD_NAME, 14)
    c.drawString(30, 550, "Sınav Programı")
    c.setFont(PDF_FONT_NAME, 10)

    y = 520
    c.drawString(30, y, "Fakulte")
    c.drawString(140, y, "Bolum")
    c.drawString(250, y, "Program")
    c.drawString(350, y, "Ders")
    c.drawString(510, y, "Gun")
    c.drawString(570, y, "Saat")
    c.drawString(620, y, "Sure")
    c.drawString(670, y, "Derslik")
    y -= 18

    for e in exams:
        if y < 40:
            c.showPage()
            c.setFont(PDF_FONT_NAME, 10)
            y = 550
        rooms = ", ".join([er.room.name for er in e.exam_rooms]) if e.exam_rooms else "-"
        c.drawString(30, y, e.department.faculty[:18])
        c.drawString(140, y, e.department.name[:18])
        c.drawString(250, y, (e.course.program or "")[:14])
        c.drawString(350, y, e.course.name[:26])
        c.drawString(510, y, e.day)
        c.drawString(570, y, e.start_time)
        c.drawString(620, y, str(e.duration))
        c.drawString(670, y, rooms[:24])
        y -= 16

    c.save()
    buff.seek(0)
    return send_file(buff, as_attachment=True, download_name="sinav_programi.pdf", mimetype="application/pdf")

@exporting_bp.route("/xlsx")
@login_required
def export_xlsx():
    dept_id = request.args.get("dept_id", type=int)
    program = (request.args.get("program") or "").strip() or None
    q = _apply_role_filters(Exam.query, dept_id, program)
    exams = q.order_by(Exam.day.asc(), Exam.start_time.asc()).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Sinav Programi"
    ws.append(["Fakulte", "Bolum", "Program", "Ders", "Gun", "Saat", "Sure", "Tur", "Derslikler"])
    for e in exams:
        rooms = ", ".join([er.room.name for er in e.exam_rooms]) if e.exam_rooms else "-"
        ws.append([
            e.department.faculty,
            e.department.name,
            e.course.program or "",
            e.course.name,
            e.day,
            e.start_time,
            e.duration,
            e.exam_type,
            rooms
        ])

    buff = BytesIO()
    wb.save(buff)
    buff.seek(0)
    return send_file(
        buff,
        as_attachment=True,
        download_name="sinav_programi.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
