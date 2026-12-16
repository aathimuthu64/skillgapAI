import json
from app.extensions import db
from app.models.user import utcnow


class Resume(db.Model):
    """Uploaded resume metadata and extracted structured JSON."""

    __tablename__ = "resumes"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), unique=True, nullable=False)
    file_type = db.Column(db.String(10), nullable=False)
    file_size_bytes = db.Column(db.Integer, nullable=False)
    extracted_text = db.Column(db.Text)
    extracted_json = db.Column(db.Text)
    verified_json = db.Column(db.Text)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="resumes")

    def get_extracted_data(self) -> dict:
        if not self.extracted_json:
            return {}
        try:
            return json.loads(self.extracted_json)
        except json.JSONDecodeError:
            return {}

    def set_extracted_data(self, data: dict) -> None:
        self.extracted_json = json.dumps(data, ensure_ascii=False)

    def get_verified_data(self) -> dict:
        if not self.verified_json:
            return {}
        try:
            return json.loads(self.verified_json)
        except json.JSONDecodeError:
            return {}

    def set_verified_data(self, data: dict) -> None:
        self.verified_json = json.dumps(data, ensure_ascii=False)
