import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
import pymupdf
from docx import Document
from app.services.confidence_engine import evaluate_extraction_confidence
from app.services.skill_extractor import SkillExtractor

logger = logging.getLogger(__name__)

EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{3,5}[\s.-]?\d{4,5}")
DOB_PATTERN = re.compile(r"(?:date\s*of\s*birth|d\.?\s*o\.?\s*b\.?)\s*[:\-]?\s*([0-3]?\d[./\-][01]?\d[./\-](?:19|20)\d{2}|(?:19|20)\d{2}[./\-][01]?\d[./\-][0-3]?\d)", re.IGNORECASE)
LINKEDIN_PATTERN = re.compile(r"(?:linkedin\s*(?:profile)?\s*[:\-]\s*([^\n]+)|((?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9_.\-/]+))", re.IGNORECASE)
GITHUB_PATTERN = re.compile(r"(?:github\s*(?:profile)?\s*[:\-]\s*([^\n]+)|((?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_.\-/]+))", re.IGNORECASE)

DEGREE_PATTERNS = [
    (r"\b(?:Ph\.?\s?D|Doctorate)\b", "Ph.D"),
    (r"\b(?:M\.?\s?Sc\.?|Master\s+of\s+Science)\b", "M.Sc"),
    (r"\b(?:M\.?\s?Tech\.?|M\.?\s?E\.?|Master\s+of\s+Technology|Master\s+of\s+Engineering)\b", "M.Tech / M.E"),
    (r"\b(?:M\.?\s?C\.?\s?A\.?|Master\s+of\s+Computer\s+Applications)\b", "MCA"),
    (r"\b(?:M\.?\s?B\.?\s?A\.?|Master\s+of\s+Business\s+Administration)\b", "MBA"),
    (r"\b(?:M\.?\s?Com\.?|Master\s+of\s+Commerce)\b", "M.Com"),
    (r"\b(?:M\.?\s?A\.?|Master\s+of\s+Arts)\b", "M.A"),
    (r"\b(?:B\.?\s?Tech\.?|B\.?\s?E\.?|Bachelor\s+of\s+Technology|Bachelor\s+of\s+Engineering)\b", "B.Tech / B.E"),
    (r"\b(?:Bachelor\s+of\s+Computer\s+Science)\b", "B.Sc Computer Science"),
    (r"\b(?:B\.?\s?Sc\.?|Bachelor\s+of\s+Science)\b", "B.Sc"),
    (r"\b(?:B\.?\s?C\.?\s?A\.?|Bachelor\s+of\s+Computer\s+Applications)\b", "BCA"),
    (r"\b(?:B\.?\s?B\.?\s?A\.?|Bachelor\s+of\s+Business\s+Administration)\b", "BBA"),
    (r"\b(?:B\.?\s?Com\.?|Bachelor\s+of\s+Commerce)\b", "B.Com"),
    (r"\b(?:B\.?\s?A\.?|Bachelor\s+of\s+Arts)\b", "B.A"),
    (r"\b(?:Diploma|Polytechnic)\b", "Diploma"),
    (r"\b(?:I\.?\s?T\.?\s?I\.?|NCVT|SCVT)\b", "ITI"),
    (r"\b(?:12th|HSC|Higher\s+Secondary(?!\s+School)|Intermediate|10\+2)\b", "12th / HSC"),
    (r"\b(?:10th|SSLC|Matriculation|Secondary\s+School\s+(?:Certificate|Exam(?:ination)?|Leaving))\b", "10th / SSLC"),
]

SECTION_HEADERS = {
    "personal_details": re.compile(r"^\s*(?:personal\s+details|personal\s+info(?:rmation)?|bio[\s\-]?data)\s*[:\-]?\s*$", re.I),
    "contact": re.compile(r"^\s*(?:contact|contact\s+details|contact\s+info(?:rmation)?|reach\s+me)\s*[:\-]?\s*$", re.I),
    "education": re.compile(r"^\s*(?:education|academic\s+qualifications?|educational\s+background|educational\s+qualifications?|academics)\s*[:\-]?\s*$", re.I),
    "programming_languages": re.compile(r"^\s*(?:programming\s+languages)\s*[:\-]?\s*$", re.I),
    "technical_skills": re.compile(r"^\s*(?:technical\s+skills|core\s+competencies|tools\s*(?:&|and)\s*technologies)\s*[:\-]?\s*$", re.I),
    "soft_skills": re.compile(r"^\s*(?:soft\s+skills|interpersonal\s+skills)\s*[:\-]?\s*$", re.I),
    "skills": re.compile(r"^\s*(?:skills|key\s+skills|skills\s*(?:&|and)\s*competencies)\s*[:\-]?\s*$", re.I),
    "projects": re.compile(r"^\s*(?:projects|academic\s+projects|key\s+projects|personal\s+projects|project\s+work)\s*[:\-]?\s*$", re.I),
    "certifications": re.compile(r"^\s*(?:certifications?|certificates|certificates?\s*(?:&|and)\s*training|training\s*(?:&|and)\s*certifications?|courses?\s*(?:&|and)\s*certifications?|licenses?\s*(?:&|and)?\s*certifications?)\s*[:\-]?\s*$", re.I),
    "experience": re.compile(r"^\s*(?:experience|work\s+experience|employment\s+history|internships?|professional\s+experience)\s*[:\-]?\s*$", re.I),
    "languages": re.compile(r"^\s*(?:languages|languages\s+known|spoken\s+languages)\s*[:\-]?\s*$", re.I),
    "summary": re.compile(r"^\s*(?:summary|objective|career\s+objective|professional\s+summary|about\s+me|profile)\s*[:\-]?\s*$", re.I),
}

KNOWN_HUMAN_LANGUAGES = {
    "tamil", "english", "hindi", "telugu", "malayalam", "kannada", "marathi",
    "bengali", "gujarati", "punjabi", "urdu", "sanskrit", "french", "german",
    "spanish", "japanese", "chinese", "arabic",
}

NON_NAME_WORDS = {
    "resume", "curriculum", "vitae", "cv", "profile", "objective", "summary",
    "personal", "details", "contact", "information", "email", "phone", "mobile",
    "address", "linkedin", "github", "education", "skills", "projects",
    "certificates", "certifications", "training", "experience", "languages",
    "graduate", "developer", "engineer", "student", "fresher", "intern",
    "learn", "build", "grow", "computer", "science",
}


@dataclass
class LayoutLine:
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    font_size: float
    is_bold: bool
    block_no: int
    region: str = "body"  # banner | left | right | body


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _identify_heading(text: str) -> Optional[str]:
    clean = _normalize_whitespace(text).lstrip("•-*▪◦ ").strip()
    if len(clean.split()) > 6:
        return None
    for sec_name, pat in SECTION_HEADERS.items():
        if pat.match(clean):
            return sec_name
    return None


def _deduplicate_page_lines(lines: list[LayoutLine]) -> list[LayoutLine]:
    """Remove faux-bold shadow duplicates drawn at nearly identical coordinates."""
    lines_sorted = sorted(lines, key=lambda ln: (round(ln.y0, 1), round(ln.x0, 1)))
    kept: list[LayoutLine] = []
    for ln in lines_sorted:
        norm = ln.text.lower()
        is_dup = False
        for prev in reversed(kept):
            if abs(ln.y0 - prev.y0) > 6.0:
                break
            if prev.text.lower() == norm and abs(ln.x0 - prev.x0) <= 10.0:
                prev.is_bold = prev.is_bold or ln.is_bold
                prev.font_size = max(prev.font_size, ln.font_size)
                is_dup = True
                break
        if not is_dup:
            kept.append(ln)
    return kept


def _detect_two_column_split(lines: list[LayoutLine], page_width: float, page_height: float) -> Optional[float]:
    """Detect clean vertical column split X coordinate if the page uses a 2-column layout."""
    body_candidates = [ln for ln in lines if ln.y0 >= page_height * 0.14]
    if len(body_candidates) < 6:
        return None

    best_sx = None
    best_score = -1
    for sx in range(int(page_width * 0.28), int(page_width * 0.56), 5):
        left = [ln for ln in body_candidates if ln.x1 <= sx + 10]
        right = [ln for ln in body_candidates if ln.x0 >= sx - 10]
        crossing = [ln for ln in body_candidates if ln.x0 < sx - 10 and ln.x1 > sx + 10]
        if len(left) >= 3 and len(right) >= 3 and len(crossing) <= 1:
            score = min(len(left), len(right)) * 10 - len(crossing) * 20
            if score > best_score:
                best_score = score
                best_sx = float(sx)
    return best_sx


def _extract_pdf_layout_lines(file_path: str) -> tuple[list[LayoutLine], bool]:
    """
    Extract layout-aware, reading-order-corrected lines from a PDF using PyMuPDF.
    Handles two-column layouts, faux-bold duplicates, and optional OCR fallback.
    """
    all_ordered: list[LayoutLine] = []
    ocr_used = False

    with pymupdf.open(file_path) as doc:
        for pno, page in enumerate(doc):
            d = page.get_text("dict")
            raw_lines: list[LayoutLine] = []
            for b_idx, block in enumerate(d.get("blocks", [])):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    txt = _normalize_whitespace("".join(s.get("text", "") for s in spans))
                    if not txt:
                        continue
                    x0, y0, x1, y1 = line.get("bbox", (0, 0, 0, 0))
                    max_sz = max((float(s.get("size", 10.0)) for s in spans), default=10.0)
                    bold = any(
                        (int(s.get("flags", 0)) & 16) or "bold" in str(s.get("font", "")).lower()
                        for s in spans
                    )
                    raw_lines.append(
                        LayoutLine(
                            page=pno,
                            x0=float(x0),
                            y0=float(y0),
                            x1=float(x1),
                            y1=float(y1),
                            text=txt,
                            font_size=max_sz,
                            is_bold=bold,
                            block_no=b_idx,
                        )
                    )

            deduped = _deduplicate_page_lines(raw_lines)
            if not deduped:
                continue

            split_x = _detect_two_column_split(deduped, page.rect.width, page.rect.height)
            if split_x is not None:
                left_body = [ln for ln in deduped if ln.y0 >= page.rect.height * 0.14 and ln.x1 <= split_x + 10]
                first_left_y = min((ln.y0 for ln in left_body), default=page.rect.height * 0.2)

                banner: list[LayoutLine] = []
                left_col: list[LayoutLine] = []
                right_col: list[LayoutLine] = []

                for ln in deduped:
                    # Lines above the left column start or spanning across the split belong to top banner
                    if ln.y0 < first_left_y - 12 or (ln.x0 < split_x - 10 and ln.x1 > split_x + 10 and ln.y0 < page.rect.height * 0.35):
                        ln.region = "banner"
                        banner.append(ln)
                    elif ln.x1 <= split_x + 10:
                        ln.region = "left"
                        left_col.append(ln)
                    else:
                        ln.region = "right"
                        right_col.append(ln)

                banner.sort(key=lambda l: (l.y0, l.x0))
                left_col.sort(key=lambda l: (l.y0, l.x0))
                right_col.sort(key=lambda l: (l.y0, l.x0))
                all_ordered.extend(banner + left_col + right_col)
            else:
                for ln in deduped:
                    ln.region = "body"
                deduped.sort(key=lambda l: (l.y0, l.x0))
                all_ordered.extend(deduped)

        # Optional OCR fallback for scanned/image-only PDFs
        total_chars = sum(len(l.text) for l in all_ordered)
        if total_chars < 30:
            logger.warning("Low text extracted from %s (%d chars); attempting optional OCR fallback.", file_path, total_chars)
            try:
                import io
                import pytesseract
                from PIL import Image

                ocr_lines: list[LayoutLine] = []
                for pno, page in enumerate(doc):
                    pix = page.get_pixmap(dpi=200)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = pytesseract.image_to_string(img)
                    for idx, raw_ln in enumerate(ocr_text.splitlines()):
                        clean = _normalize_whitespace(raw_ln)
                        if clean:
                            ocr_lines.append(
                                LayoutLine(pno, 0.0, float(idx * 15), 500.0, float(idx * 15 + 12), clean, 10.0, False, idx, "body")
                            )
                if ocr_lines:
                    all_ordered = ocr_lines
                    ocr_used = True
            except Exception as ocr_exc:
                logger.info("Optional OCR fallback skipped/unavailable: %s", ocr_exc)

    return all_ordered, ocr_used


def _group_region_lines(lines: list[LayoutLine]) -> list[LayoutLine]:
    """
    Group wrapped continuation lines within the same column & block into clean logical lines,
    while keeping headings, bullets, field labels, and distinct paragraphs separate.
    """
    if not lines:
        return []

    label_start_re = re.compile(
        r"^(?:phone|mobile|email|e-mail|address|date\s*of\s*birth|dob|linkedin|github|location)\s*[:\-]",
        re.IGNORECASE,
    )
    bullet_start_re = re.compile(r"^[•\-*▪◦]")

    grouped: list[LayoutLine] = []
    for curr in lines:
        if _identify_heading(curr.text):
            # Remove consecutive duplicate section headings
            if grouped and grouped[-1].text.lower() == curr.text.lower():
                continue
            grouped.append(curr)
            continue

        if not grouped:
            grouped.append(curr)
            continue

        prev = grouped[-1]
        if _identify_heading(prev.text):
            grouped.append(curr)
            continue

        same_region = (prev.page == curr.page and prev.region == curr.region)
        v_gap = curr.y0 - prev.y1
        same_block = (
            prev.block_no == curr.block_no
            and same_region
            and prev.is_bold == curr.is_bold
            and v_gap <= max(8.0, prev.font_size * 0.85)
        )
        starts_new_field = bool(
            label_start_re.match(curr.text)
            or bullet_start_re.match(curr.text)
            or re.match(r"^(?:ug|pg|final[\-\s]?year|built|developed|designed|implemented|description|technologies|tech\s*stack)\b", curr.text, re.I)
        )
        prev_ends_complete_paren = prev.text.endswith(")") and bool(re.search(r"\(\d{1,2}.*\)$", prev.text))
        degree_to_inst_transition = bool(
            _match_degree_in_line(prev.text)
            and re.search(r"\b(?:University|College|Institute|IIT|NIT|School|NHSS|Academy|Polytechnic)\b", curr.text, re.I)
            and not _match_degree_in_line(curr.text)
        )

        if same_block and not starts_new_field and not prev_ends_complete_paren and not degree_to_inst_transition:
            prev.text = _normalize_whitespace(f"{prev.text} {curr.text}")
            prev.y1 = max(prev.y1, curr.y1)
            prev.x1 = max(prev.x1, curr.x1)
        else:
            grouped.append(curr)

    return grouped


def extract_text_from_pdf(file_path: str) -> str:
    """Extract clean reading-order text from a PDF file using layout-aware PyMuPDF."""
    lines, _ = _extract_pdf_layout_lines(file_path)
    grouped = _group_region_lines(lines)
    return "\n".join(ln.text for ln in grouped).strip()


def extract_text_from_docx(file_path: str) -> str:
    """Extract paragraph and table text from a DOCX file using python-docx."""
    doc = Document(file_path)
    lines = []
    for para in doc.paragraphs:
        if para.text and para.text.strip():
            lines.append(_normalize_whitespace(para.text))
    for table in doc.tables:
        for row in table.rows:
            row_cells = [_normalize_whitespace(cell.text) for cell in row.cells if cell.text and cell.text.strip()]
            if row_cells:
                lines.append(" | ".join(row_cells))
    return "\n".join(lines).strip()


def extract_text_from_resume(file_path: str, file_type: str) -> str:
    ext = file_type.lower().lstrip(".")
    if ext == "pdf":
        return extract_text_from_pdf(file_path)
    if ext == "docx":
        return extract_text_from_docx(file_path)
    raise ValueError(f"Unsupported resume file type: {file_type}")


def _classify_sections(lines: list[LayoutLine]) -> dict[str, list[LayoutLine]]:
    """Classify grouped layout lines into canonical resume sections without keeping headings as content."""
    sections: dict[str, list[LayoutLine]] = {"header": []}
    current = "header"
    for ln in lines:
        sec_key = _identify_heading(ln.text)
        if sec_key:
            current = sec_key
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(ln)
    return sections


def _extract_name(sections: dict[str, list[LayoutLine]], email: Optional[str]) -> Optional[str]:
    """Extract candidate name using document structure, font prominence, and header context."""
    candidates = sections.get("header", []) + sections.get("personal_details", [])
    if not candidates:
        return None

    # Sort banner/header lines preferring larger font size and top Y position
    ranked = sorted(
        candidates,
        key=lambda l: (-round(l.font_size, 1), 0 if l.region == "banner" else 1, l.y0),
    )

    for ln in ranked:
        txt = ln.text.strip()
        if _identify_heading(txt):
            continue
        if ":" in txt or "@" in txt or "http" in txt.lower() or "|" in txt:
            continue
        if re.search(r"\d", txt):
            continue
        if email and email.lower() in txt.lower():
            continue

        clean = re.sub(r"[^A-Za-z\s.]", " ", txt).strip()
        words = [w for w in clean.split() if w]
        if not (2 <= len(words) <= 4):
            continue
        if any(w.lower().strip(".") in NON_NAME_WORDS for w in words):
            continue

        # Normalize ALL-CAPS names cleanly while keeping single-letter initials uppercase
        formatted = []
        for w in words:
            if w.isupper() and len(w) > 1:
                formatted.append(w.capitalize())
            else:
                formatted.append(w)
        return " ".join(formatted)
    return None


def _extract_phone(text: str) -> Optional[str]:
    for match in PHONE_PATTERN.finditer(text):
        digits = re.sub(r"\D", "", match.group(0))
        if 10 <= len(digits) <= 13:
            return match.group(0).strip()
    return None


def _extract_personal_and_contact(sections: dict[str, list[LayoutLine]], full_text: str) -> dict:
    contact_text = "\n".join(l.text for l in sections.get("contact", []) + sections.get("personal_details", []) + sections.get("header", []))
    search_pool = contact_text if contact_text.strip() else full_text

    email_match = EMAIL_PATTERN.search(search_pool) or EMAIL_PATTERN.search(full_text)
    email = email_match.group(0) if email_match else None
    phone = _extract_phone(search_pool) or _extract_phone(full_text)
    full_name = _extract_name(sections, email)

    dob_match = DOB_PATTERN.search(search_pool) or DOB_PATTERN.search(full_text)
    dob_raw = dob_match.group(1).strip() if dob_match else None
    dob_iso = None
    if dob_raw:
        for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
            try:
                dob_iso = datetime.strptime(dob_raw, fmt).strftime("%Y-%m-%d")
                break
            except ValueError:
                continue

    address = None
    for ln in sections.get("personal_details", []) + sections.get("contact", []):
        m = re.match(r"^\s*address\s*[:\-]\s*(.+)$", ln.text, re.I)
        if m:
            address = m.group(1).strip()
            break

    current_location = None
    if address:
        # Derive city/state phrase conservatively from address tail if comma-separated
        parts = [p.strip() for p in address.split(",") if p.strip()]
        if len(parts) >= 2:
            tail = ", ".join(parts[-2:])
            tail_clean = re.sub(r"\b\d{5,6}\b\s*[-–]?\s*", "", tail).strip(" -,")
            if tail_clean:
                current_location = tail_clean
    else:
        for ln in sections.get("personal_details", []) + sections.get("contact", []):
            m = re.match(r"^\s*(?:location|city|current\s+location)\s*[:\-]\s*(.+)$", ln.text, re.I)
            if m:
                current_location = m.group(1).strip()
                break

    li_match = LINKEDIN_PATTERN.search(search_pool)
    linkedin = (li_match.group(1) or li_match.group(2)).strip() if li_match else None

    gh_match = GITHUB_PATTERN.search(search_pool)
    github = (gh_match.group(1) or gh_match.group(2)).strip() if gh_match else None

    return {
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "date_of_birth": dob_iso or dob_raw,
        "date_of_birth_display": dob_raw,
        "address": address,
        "current_location": current_location,
        "linkedin_profile": linkedin,
        "github_profile": github,
    }


def _match_degree_in_line(text: str) -> Optional[str]:
    for pat, label in DEGREE_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            return label
    return None


def _extract_education_entries(sections: dict[str, list[LayoutLine]], all_lines: list[LayoutLine]) -> dict:
    """Extract every educational qualification entry separately with institution, years, score, and status."""
    edu_lines = sections.get("education", [])
    target = edu_lines if edu_lines else all_lines

    entries: list[dict] = []
    current_entry: Optional[dict] = None
    current_year = datetime.now().year

    inst_re = re.compile(r"\b(?:University|College|Institute|IIT|NIT|School|NHSS|Academy|Polytechnic)\b", re.IGNORECASE)
    range_re = re.compile(r"\b((?:19|20)\d{2})\s*[–\-to]+\s*((?:19|20)\d{2}|present|pursuing)\b", re.IGNORECASE)
    single_year_re = re.compile(r"\b((?:19|20)\d{2})\b")
    score_re = re.compile(r"(\d+(?:\.\d+)?\s*%|\d+(?:\.\d+)?\s*CGPA)", re.IGNORECASE)

    def _finalize(entry: dict):
        raw = entry["raw_text"]
        # Extract years
        rm = range_re.search(raw)
        if rm:
            entry["start_year"] = int(rm.group(1))
            end_tok = rm.group(2).lower()
            entry["end_year"] = int(end_tok) if end_tok.isdigit() else None
        else:
            yrs = [int(y) for y in single_year_re.findall(raw)]
            if yrs:
                entry["end_year"] = max(yrs)

        # Extract score / CGPA
        sm = score_re.search(raw)
        if sm:
            entry["percentage_or_cgpa"] = sm.group(1).strip()

        # Status: Pursuing vs Completed (never assume pursuing or future year is completed)
        if re.search(r"\b(?:pursuing|present|ongoing|expected|appearing)\b", raw, re.IGNORECASE) or (
            entry["end_year"] and entry["end_year"] > current_year
        ):
            entry["status"] = "Pursuing"
        else:
            entry["status"] = "Completed"

        # Extract institution name cleanly
        for part in entry["parts"][1:] if len(entry["parts"]) > 1 else entry["parts"]:
            if inst_re.search(part):
                inst_clean = re.split(r"[,|]\s*(?:19|20)\d{2}", part)[0].strip(" |,-")
                if inst_clean and inst_clean.lower() != entry["degree"].lower():
                    entry["institution"] = inst_clean[:180]
                    break
        if not entry["institution"] and inst_re.search(raw):
            m_inst = re.search(r"([A-Za-z0-9'.\-\s]+?\b(?:University|College|Institute|School|NHSS|Academy)\b[^,|]*)", raw, re.I)
            if m_inst:
                entry["institution"] = m_inst.group(1).strip(" |,-")[:180]

        entry.pop("parts", None)
        entry.pop("raw_text", None)
        entries.append(entry)

    for ln in target:
        txt = ln.text.strip()
        canon = _match_degree_in_line(txt)
        if canon:
            if current_entry is not None:
                _finalize(current_entry)
            # Keep crisp display degree label (strip trailing "(Present)" or year suffix)
            degree_display = re.split(r"\s*[|\-–]\s*(?=[A-Z0-9])", txt)[0].strip()
            degree_display = re.sub(r"\s*\((?:present|pursuing|ongoing)\)\s*$", "", degree_display, flags=re.I).strip()
            if len(degree_display) > 70:
                degree_display = canon
            current_entry = {
                "degree": degree_display,
                "canonical_degree": canon,
                "institution": None,
                "start_year": None,
                "end_year": None,
                "percentage_or_cgpa": None,
                "status": "Completed",
                "parts": [txt],
                "raw_text": txt,
            }
        elif current_entry is not None and edu_lines:
            current_entry["parts"].append(txt)
            current_entry["raw_text"] = f"{current_entry['raw_text']} | {txt}"

    if current_entry is not None:
        _finalize(current_entry)

    # Determine highest completed and highest overall qualification
    completed = [e for e in entries if e["status"] == "Completed"]
    highest_overall = entries[0]["canonical_degree"] if entries else None
    highest_completed = completed[0]["canonical_degree"] if completed else highest_overall
    first_inst = next((e["institution"] for e in entries if e["institution"]), None)
    grad_year = next((e["end_year"] for e in entries if e["end_year"]), None)

    return {
        "qualifications": entries,
        "highest_qualification": highest_overall,
        "highest_completed_qualification": highest_completed,
        "college_university": first_inst,
        "graduation_year": grad_year,
    }


def _extract_projects(sections: dict[str, list[LayoutLine]], extractor: SkillExtractor) -> list[dict]:
    """Extract structured projects (title, description, technologies, project_type) without heading contamination."""
    proj_lines = sections.get("projects", [])
    if not proj_lines:
        return []

    projects: list[dict] = []
    current: Optional[dict] = None

    def _classify_type(text: str) -> str:
        low = text.lower()
        if any(k in low for k in ["ug ", "pg ", "college", "final-year", "final year", "academic", "semester", "university"]):
            return "Academic"
        if any(k in low for k in ["client", "company", "internship", "production", "enterprise", "industry"]):
            return "Professional"
        return "Personal"

    for idx, ln in enumerate(proj_lines):
        txt = ln.text.lstrip("•-*▪◦ ").strip()
        if not txt or _identify_heading(txt):
            continue

        is_desc_line = bool(
            re.match(r"^(?:ug|pg|final[\-\s]?year|built|developed|designed|implemented|description|technologies|tech\s*stack)\b", txt, re.I)
        )
        if current is None or (ln.is_bold and not is_desc_line) or (not is_desc_line and len(txt.split()) <= 10 and idx == 0):
            if current is not None:
                projects.append(current)
            current = {
                "title": txt[:200],
                "description": "",
                "technologies": [],
                "project_type": _classify_type(txt),
            }
        else:
            current["description"] = f"{current['description']} {txt}".strip()
            if _classify_type(txt) != "Personal":
                current["project_type"] = _classify_type(txt)

    if current is not None:
        projects.append(current)

    for p in projects:
        combined = f"{p['title']} {p['description']}"
        sk = extractor.extract_skills(combined)
        p["technologies"] = sk["all_skills"]
        if not p["description"]:
            p["description"] = None

    return projects


def _extract_certifications(sections: dict[str, list[LayoutLine]]) -> list[dict]:
    """Extract each certificate individually with full title, issuer, training type, and date/duration."""
    cert_lines = sections.get("certifications", [])
    if not cert_lines:
        return []

    records: list[dict] = []
    date_re = re.compile(r"\(([^)]*(?:20\d{2}|19\d{2}|days?|weeks?|months?)[^)]*)\)\s*$", re.IGNORECASE)
    year_re = re.compile(r"\b(20\d{2}|19\d{2})\b")

    for ln in cert_lines:
        raw = ln.text.lstrip("•-*▪◦ ").strip()
        if not raw or _identify_heading(raw):
            continue

        date_or_duration = None
        dm = date_re.search(raw)
        core = raw
        if dm:
            date_or_duration = dm.group(1).strip()
            core = raw[:dm.start()].strip(" ,–-")
        else:
            ym = year_re.search(raw)
            if ym:
                date_or_duration = ym.group(1)

        # Infer training / certificate type
        low = raw.lower()
        if "webinar" in low:
            training_type = "Webinar"
        elif "industrial exposure" in low:
            training_type = "Industrial Exposure Training"
        elif "hands-on training" in low or "workshop" in low:
            training_type = "Hands-on Training"
        elif "training" in low:
            training_type = "Training"
        else:
            training_type = "Certification"

        # Extract issuer organization conservatively when separated by comma or known vendor prefix
        issuer = None
        name = raw
        if "," in core:
            left_part, right_part = core.rsplit(",", 1)
            if len(right_part.strip().split()) >= 2:
                issuer = right_part.strip()
                name = left_part.strip()
        elif raw.lower().startswith("oracle "):
            issuer = "Oracle"

        records.append({
            "name": raw,
            "short_name": name,
            "issuer": issuer,
            "training_type": training_type,
            "date_or_duration": date_or_duration,
        })

    return records


def _extract_work_experience(sections: dict[str, list[LayoutLine]]) -> tuple[list[dict], float, str]:
    """Extract only explicitly mentioned work experience; never invent or infer from dates elsewhere."""
    exp_lines = sections.get("experience", [])
    if not exp_lines:
        return [], 0.0, "Not mentioned in resume"

    entries = []
    for ln in exp_lines:
        txt = ln.text.lstrip("•-*▪◦ ").strip()
        if txt and not _identify_heading(txt):
            entries.append({"role_title": txt[:180]})

    if not entries:
        return [], 0.0, "Not mentioned in resume"

    pool = "\n".join(e["role_title"] for e in entries)
    years_val = 0.0
    ym = re.findall(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b", pool, re.I)
    if ym:
        years_val = round(max(float(y) for y in ym), 1)
    else:
        mm = re.findall(r"(\d+)\s*(?:months?|mos?)\b", pool, re.I)
        if mm:
            years_val = round(max(int(m) for m in mm) / 12.0, 1)

    return entries, years_val, "Extracted from resume"


def _extract_human_languages(sections: dict[str, list[LayoutLine]]) -> list[str]:
    """Extract spoken/written human languages separately from programming languages."""
    lang_lines = sections.get("languages", [])
    if not lang_lines:
        return []

    langs: list[str] = []
    seen = set()
    for ln in lang_lines:
        for token in re.split(r"[,|/•]+", ln.text):
            clean = re.sub(r"\([^)]*\)", "", token).strip(" .:-")
            if not clean:
                continue
            low = clean.lower()
            if low in KNOWN_HUMAN_LANGUAGES or (clean.isalpha() and 3 <= len(clean) <= 20):
                canon = clean.capitalize()
                if canon.lower() not in seen:
                    seen.add(canon.lower())
                    langs.append(canon)
    return langs


def parse_resume(file_path: str, file_type: str, skill_extractor: Optional[SkillExtractor] = None) -> dict:
    """
    Layout-aware, section-classified resume parser for PDF and DOCX files.
    Never fabricates missing details or infers unrelated skills from URLs/certificates.
    """
    ext = file_type.lower().lstrip(".")
    ocr_used = False
    if ext == "pdf":
        layout_lines, ocr_used = _extract_pdf_layout_lines(file_path)
        grouped_lines = _group_region_lines(layout_lines)
    elif ext == "docx":
        raw_docx = extract_text_from_docx(file_path)
        grouped_lines = [
            LayoutLine(0, 0.0, float(i * 15), 500.0, float(i * 15 + 12), ln, 10.0, False, i, "body")
            for i, ln in enumerate(raw_docx.splitlines())
            if ln.strip()
        ]
    else:
        raise ValueError(f"Unsupported resume file type: {file_type}")

    raw_text = "\n".join(ln.text for ln in grouped_lines).strip()
    sections = _classify_sections(grouped_lines)
    detected_headings = {
        _identify_heading(ln.text)
        for ln in grouped_lines
        if _identify_heading(ln.text)
    }
    sections_present = {
        "header_banner": bool(sections.get("header")),
        "personal_details": "personal_details" in detected_headings,
        "contact": "contact" in detected_headings,
        "education": "education" in detected_headings,
        "skills": "skills" in detected_headings,
        "programming_languages": "programming_languages" in detected_headings,
        "technical_skills": "technical_skills" in detected_headings,
        "soft_skills": "soft_skills" in detected_headings,
        "projects": "projects" in detected_headings,
        "certifications": "certifications" in detected_headings,
        "experience": "experience" in detected_headings,
        "languages": "languages" in detected_headings,
    }

    extractor = skill_extractor or SkillExtractor.from_database()

    personal = _extract_personal_and_contact(sections, raw_text)
    edu_info = _extract_education_entries(sections, grouped_lines)

    # Extract skills per section with exact source provenance and evidence
    section_chunks: list[tuple[str, str, str]] = []
    for sec_key, sec_label in [
        ("skills", "Skills"),
        ("programming_languages", "Programming Languages"),
        ("technical_skills", "Technical Skills"),
        ("soft_skills", "Soft Skills"),
    ]:
        for ln in sections.get(sec_key, []):
            section_chunks.append((sec_label, "Directly mentioned in resume", ln.text))

    for ln in sections.get("projects", []):
        section_chunks.append(("Projects", "Found in project description", ln.text))

    for ln in sections.get("certifications", []):
        section_chunks.append(("Certifications & Training", "Found in certification or training", ln.text))

    for sec_key, sec_label in [("experience", "Work Experience"), ("summary", "Summary")]:
        for ln in sections.get(sec_key, []):
            section_chunks.append((sec_label, "Inferred from contextual information", ln.text))

    if not (sections.get("skills") or sections.get("programming_languages") or sections.get("technical_skills")):
        # Fallback for unsectioned resumes: scan header lines (excluding URLs/handles)
        for ln in sections.get("header", []):
            section_chunks.append(("Header", "Inferred from contextual information", ln.text))

    skills_info = extractor.extract_skills_with_sources(section_chunks)

    projects = _extract_projects(sections, extractor)
    certifications = _extract_certifications(sections)
    work_experience, experience_years, experience_status = _extract_work_experience(sections)
    languages = _extract_human_languages(sections)

    missing_fields = []
    if not personal["full_name"]:
        missing_fields.append("Full Name")
    if not personal["email"]:
        missing_fields.append("Email")
    if not personal["phone"]:
        missing_fields.append("Phone Number")
    if not edu_info["highest_qualification"]:
        missing_fields.append("Educational Qualification")
    if not edu_info["college_university"]:
        missing_fields.append("College / University")
    if not skills_info["all_skills"]:
        missing_fields.append("Technical Skills")

    result = {
        "raw_text": raw_text,
        "ocr_used": ocr_used,
        "full_name": personal["full_name"],
        "email": personal["email"],
        "phone": personal["phone"],
        "date_of_birth": personal["date_of_birth"],
        "address": personal["address"],
        "current_location": personal["current_location"],
        "linkedin_profile": personal["linkedin_profile"],
        "github_profile": personal["github_profile"],
        "educational_qualifications": edu_info["qualifications"],
        "highest_qualification": edu_info["highest_qualification"],
        "highest_completed_qualification": edu_info["highest_completed_qualification"],
        "college_university": edu_info["college_university"],
        "graduation_year": edu_info["graduation_year"],
        "programming_languages": skills_info["programming_languages"],
        "frameworks": skills_info["frameworks"],
        "database_skills": skills_info["database_skills"],
        "technical_skills": skills_info["technical_skills"],
        "soft_skills": skills_info["soft_skills"],
        "domain_skills": skills_info["domain_skills"],
        "all_skills": skills_info["all_skills"],
        "matched_synonyms": skills_info["matched_synonyms"],
        "skill_details": skills_info["skill_details"],
        "skill_records": skills_info["skill_records"],
        "projects": projects,
        "certifications": certifications,
        "work_experience": work_experience,
        "experience_years": experience_years,
        "experience_status": experience_status,
        "languages": languages,
        "missing_fields": missing_fields,
    }
    result["confidence"] = evaluate_extraction_confidence(result, sections_present, ocr_used=ocr_used)
    return result
