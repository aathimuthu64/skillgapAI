import json
from app.extensions import db
from app.models.user import utcnow


class JobMatch(db.Model):
    """Saved private job match score and explainability breakdown."""

    __tablename__ = "job_matches"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    private_job_id = db.Column(db.Integer, db.ForeignKey("private_jobs.id", ondelete="CASCADE"), nullable=False)
    match_score = db.Column(db.Float, nullable=False, index=True)
    match_category = db.Column(db.String(40), nullable=False)
    mandatory_qualified = db.Column(db.Boolean, nullable=False, default=True)
    matched_skills_json = db.Column(db.Text)
    missing_skills_json = db.Column(db.Text)
    breakdown_json = db.Column(db.Text)
    reason = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="job_matches")
    private_job = db.relationship("PrivateJob")

    def get_breakdown(self) -> dict:
        try:
            return json.loads(self.breakdown_json or "{}")
        except json.JSONDecodeError:
            return {}


class EligibilityResult(db.Model):
    """Saved deterministic government job eligibility check result."""

    __tablename__ = "eligibility_results"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    government_job_id = db.Column(db.Integer, db.ForeignKey("government_jobs.id", ondelete="CASCADE"), nullable=False)
    status = db.Column(db.String(50), nullable=False)
    checks_json = db.Column(db.Text, nullable=False)
    summary_explanation = db.Column(db.Text)
    checked_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="eligibility_results")
    government_job = db.relationship("GovernmentJob")

    def get_checks(self) -> list:
        try:
            return json.loads(self.checks_json or "[]")
        except json.JSONDecodeError:
            return []


class SkillGapReport(db.Model):
    """Historical snapshot of skill gap analysis for progress tracking."""

    __tablename__ = "skill_gap_reports"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_sector = db.Column(db.String(20), nullable=False, default="private")
    private_job_id = db.Column(db.Integer, db.ForeignKey("private_jobs.id", ondelete="SET NULL"), nullable=True)
    government_job_id = db.Column(db.Integer, db.ForeignKey("government_jobs.id", ondelete="SET NULL"), nullable=True)
    job_title_snapshot = db.Column(db.String(200), nullable=False)
    skill_match_percentage = db.Column(db.Float, nullable=False)
    matched_skills_json = db.Column(db.Text)
    missing_skills_json = db.Column(db.Text)
    recommendations_json = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="skill_gap_reports")

    def get_matched_skills(self) -> list:
        try:
            return json.loads(self.matched_skills_json or "[]")
        except json.JSONDecodeError:
            return []

    def get_missing_skills(self) -> list:
        try:
            return json.loads(self.missing_skills_json or "[]")
        except json.JSONDecodeError:
            return []


class SavedJob(db.Model):
    """User bookmarked private or government jobs."""

    __tablename__ = "saved_jobs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    job_sector = db.Column(db.String(20), nullable=False)  # 'private' | 'government'
    private_job_id = db.Column(db.Integer, db.ForeignKey("private_jobs.id", ondelete="CASCADE"), nullable=True)
    government_job_id = db.Column(db.Integer, db.ForeignKey("government_jobs.id", ondelete="CASCADE"), nullable=True)
    notes = db.Column(db.String(255))
    saved_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="saved_jobs")
    private_job = db.relationship("PrivateJob")
    government_job = db.relationship("GovernmentJob")


class Notification(db.Model):
    """Smart job alerts and official/admin system notifications."""

    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(50), nullable=False, default="System")
    link_url = db.Column(db.String(500))
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    is_global = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="notifications")


class UserJobApplication(db.Model):
    """User tracking of applied, saved, admit-card, and exam-stage government jobs."""

    __tablename__ = "user_job_applications"
    __table_args__ = (db.UniqueConstraint("user_id", "government_job_id", name="uq_user_gov_app"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    government_job_id = db.Column(db.Integer, db.ForeignKey("government_jobs.id", ondelete="CASCADE"), nullable=False)
    application_status = db.Column(db.String(40), nullable=False, default="Applied")  # Saved | Applied | Admit Card Downloaded | Exam Completed
    application_reference = db.Column(db.String(100))
    notes = db.Column(db.String(255))
    applied_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User")
    government_job = db.relationship("GovernmentJob")


class UserReminderSetting(db.Model):
    """Configurable user preferences for government recruitment & exam reminders."""

    __tablename__ = "user_reminder_settings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    remind_opening = db.Column(db.Boolean, nullable=False, default=True)
    remind_closing_days = db.Column(db.Integer, nullable=False, default=5)
    remind_exam_days = db.Column(db.Integer, nullable=False, default=7)
    remind_admit_card = db.Column(db.Boolean, nullable=False, default=True)
    remind_result = db.Column(db.Boolean, nullable=False, default=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User")


class AdminLog(db.Model):
    """Audit trail of administrative actions."""

    __tablename__ = "admin_logs"

    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    action = db.Column(db.String(120), nullable=False)
    target_table = db.Column(db.String(80))
    target_id = db.Column(db.Integer)
    details = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    admin = db.relationship("User")
