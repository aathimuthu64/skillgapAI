import os
import re
import uuid
from werkzeug.utils import secure_filename

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def is_valid_email(email: str) -> bool:
    return bool(email and EMAIL_REGEX.match(email.strip()))


def validate_resume_file(file_storage, max_bytes: int = 5 * 1024 * 1024) -> tuple[bool, str, str]:
    """
    Validate uploaded resume file type, magic header bytes, and size.
    Handles mobile content-URI / Unicode filenames safely by verifying magic bytes.
    Returns (is_valid, file_extension, error_message).
    """
    if not file_storage or not file_storage.filename:
        return False, "", "No file selected for upload."

    raw_name = file_storage.filename.strip()
    raw_ext = os.path.splitext(raw_name)[1].lstrip(".").lower() if "." in raw_name else ""
    if raw_ext and raw_ext not in {"pdf", "docx"}:
        return False, "", "Unsupported file type. Only PDF and DOCX resumes are allowed."

    # Inspect stream size and magic bytes safely without consuming stream permanently
    stream = file_storage.stream
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)

    if size <= 0:
        return False, "", "Uploaded file is empty."
    if size > max_bytes:
        return False, "", f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB."

    header = stream.read(1024)
    stream.seek(0)
    clean_header = header.lstrip(b"\xef\xbb\xbf\r\n\t \x00")
    is_pdf = clean_header.startswith(b"%PDF") or b"%PDF-" in header[:256]
    is_docx = header.startswith(b"PK\x03\x04")

    if raw_ext == "pdf":
        if not is_pdf:
            return False, "", "Invalid PDF file signature. Please upload a valid PDF document."
        return True, "pdf", ""
    if raw_ext == "docx":
        if not is_docx:
            return False, "", "Invalid DOCX file signature. Please upload a valid Word (.docx) document."
        return True, "docx", ""

    # Mobile browsers/drive pickers may omit extension; infer strictly from magic signature
    if is_pdf:
        return True, "pdf", ""
    if is_docx:
        return True, "docx", ""

    return False, "", "Invalid file name or unsupported content. Please upload a valid PDF or DOCX file."


def generate_safe_stored_filename(user_id: int, original_filename: str, fallback_ext: str = "pdf") -> str:
    """Create a collision-free, sanitized filename for local disk storage."""
    clean_name = secure_filename((original_filename or "").strip()) or "resume"
    ext = clean_name.rsplit(".", 1)[-1].lower() if "." in clean_name else ""
    if ext not in {"pdf", "docx"}:
        ext = fallback_ext if fallback_ext in {"pdf", "docx"} else "pdf"
    return f"user_{user_id}_{uuid.uuid4().hex[:12]}.{ext}"
