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
    Returns (is_valid, file_extension, error_message).
    """
    if not file_storage or not file_storage.filename:
        return False, "", "No file selected for upload."

    original_name = secure_filename(file_storage.filename)
    if "." not in original_name:
        return False, "", "Invalid file name. Please upload a PDF or DOCX file."

    ext = original_name.rsplit(".", 1)[1].lower()
    if ext not in {"pdf", "docx"}:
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

    header = stream.read(8)
    stream.seek(0)

    if ext == "pdf" and not header.startswith(b"%PDF"):
        return False, "", "Invalid PDF file signature. Please upload a valid PDF document."
    if ext == "docx" and not header.startswith(b"PK\x03\x04"):
        return False, "", "Invalid DOCX file signature. Please upload a valid Word (.docx) document."

    return True, ext, ""


def generate_safe_stored_filename(user_id: int, original_filename: str) -> str:
    """Create a collision-free, sanitized filename for local disk storage."""
    clean_name = secure_filename(original_filename) or "resume"
    ext = clean_name.rsplit(".", 1)[-1].lower() if "." in clean_name else "pdf"
    return f"user_{user_id}_{uuid.uuid4().hex[:12]}.{ext}"
