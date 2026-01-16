import re

HEADER_HINTS = [
    "ogrenci no",
    "ogrenci",
    "\u00f6\u011frenci no",
    "\u00f6\u011frenci",
]

def _looks_like_header(line):
    lowered = line.lower()
    return any(hint in lowered for hint in HEADER_HINTS)

def _clean_name(text):
    if not text:
        return ""
    tokens = text.split()
    name_tokens = []
    for tok in tokens:
        if re.match(r"^\d", tok):
            break
        lower = tok.lower()
        if lower in {"tekrar", "devam", "almis"}:
            break
        if tok.endswith("."):
            break
        name_tokens.append(tok)
    return " ".join(name_tokens) if name_tokens else text

def parse_student_list(raw_text):
    rows = []
    for line in (raw_text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if _looks_like_header(line):
            continue

        cols = re.split(r"\s{2,}|\t", line)
        if len(cols) >= 4 and cols[0].isdigit():
            student_no = cols[2].strip()
            full_name = cols[3].strip()
            if not re.match(r"^\d+$", student_no):
                continue
        else:
            match = re.search(r"\b\d{6,}\b", line)
            if not match:
                continue
            student_no = match.group(0)
            after = line[match.end():].strip()
            full_name = _clean_name(after)

        full_name = " ".join(full_name.split())
        if not full_name:
            full_name = f"Ogrenci {student_no}"
        rows.append((student_no, full_name))
    return rows
