import io
import os
import tempfile
import pymupdf
import pytest
from docx import Document
from config import TestingConfig
from app import create_app
from app.extensions import db
from app.services.seed_service import seed_all_demo_data


@pytest.fixture
def app():
    with tempfile.TemporaryDirectory() as tmpdir:
        class LocalTestConfig(TestingConfig):
            UPLOAD_FOLDER = os.path.join(tmpdir, "uploads")
            REPORT_FOLDER = os.path.join(tmpdir, "reports")

        app = create_app(LocalTestConfig)
        with app.app_context():
            db.create_all()
            seed_all_demo_data()
            yield app
            db.session.remove()
            db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def make_sample_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def make_sample_docx_bytes(lines: list[str]) -> bytes:
    doc = Document()
    for ln in lines:
        doc.add_paragraph(ln)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
