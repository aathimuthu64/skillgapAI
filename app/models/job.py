import json
from app.extensions import db
from app.models.user import utcnow


class Company(db.Model):
    """Private sector employers."""

    __tablename__ = "companies"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(180), unique=True, nullable=False)
    industry = db.Column(db.String(120))
    location = db.Column(db.String(150))
    website = db.Column(db.String(255))
    description = db.Column(db.Text)
    is_demo_data = db.Column(db.Boolean, nullable=False, default=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    private_jobs = db.relationship("PrivateJob", back_populates="company", cascade="all, delete-orphan")


class PrivateJob(db.Model):
    """Private sector job listings with transparent source and demo labels."""

    __tablename__ = "private_jobs"

    id = db.Column(db.Integer, primary_key=True)
    job_code = db.Column(db.String(40), unique=True, nullable=False)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    category = db.Column(db.String(100), default="Software Development")
    description = db.Column(db.Text, nullable=False)
    required_qualification = db.Column(db.String(180), nullable=False)
    required_languages = db.Column(db.String(255))
    required_experience_years = db.Column(db.Float, nullable=False, default=0.0)
    salary_min = db.Column(db.Integer)
    salary_max = db.Column(db.Integer)
    salary_display = db.Column(db.String(100))
    location = db.Column(db.String(150), nullable=False, index=True)
    job_type = db.Column(db.String(40), nullable=False, default="Full-Time")
    application_url = db.Column(db.String(500), nullable=False)
    source_url = db.Column(db.String(500), nullable=False)
    posted_date = db.Column(db.Date, nullable=False, index=True)
    last_date = db.Column(db.Date)
    last_verified_date = db.Column(db.Date, nullable=False)
    vacancy_status = db.Column(db.String(20), nullable=False, default="Open", index=True)
    is_demo_data = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    company = db.relationship("Company", back_populates="private_jobs")
    required_skill_links = db.relationship(
        "JobRequiredSkill",
        foreign_keys="JobRequiredSkill.private_job_id",
        back_populates="private_job",
        cascade="all, delete-orphan",
    )

    def get_required_skills(self) -> list[str]:
        return [link.skill.name for link in self.required_skill_links if link.skill]


class GovernmentSource(db.Model):
    """Configurable official government recruitment authorities and source adapters."""

    __tablename__ = "government_sources"

    id = db.Column(db.Integer, primary_key=True)
    organization_name = db.Column(db.String(200), unique=True, nullable=False)
    short_code = db.Column(db.String(40), nullable=False, index=True)  # UPSC, SSC, RRB, IBPS, TNPSC, etc.
    authority_type = db.Column(db.String(80), nullable=False, default="Central Government")
    official_portal_url = db.Column(db.String(500), nullable=False)
    feed_url = db.Column(db.String(500))
    adapter_type = db.Column(db.String(40), nullable=False, default="html_portal")  # api_feed | html_portal | pdf_notice | manual_verified
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    fetch_interval_hours = db.Column(db.Integer, nullable=False, default=6)
    last_synced_at = db.Column(db.DateTime)
    last_sync_status = db.Column(db.String(40), default="Pending")  # Success | Unavailable | Error | Manual Only | Pending
    last_error_message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    jobs = db.relationship("GovernmentJob", back_populates="source_org")
    sync_logs = db.relationship("GovernmentSyncLog", back_populates="source_org", cascade="all, delete-orphan")


class GovernmentJob(db.Model):
    """Government sector recruitment notifications with lifecycle, source & verification tracking."""

    __tablename__ = "government_jobs"

    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, db.ForeignKey("government_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    recruitment_name = db.Column(db.String(220), nullable=False)
    department = db.Column(db.String(200), nullable=False)
    recruitment_board = db.Column(db.String(120), default="Central Recruitment Board", index=True)
    exam_category = db.Column(db.String(80), default="Central Government", index=True)
    job_type = db.Column(db.String(40), default="Technical")  # Technical | Non-Technical
    post_name = db.Column(db.String(180), nullable=False)
    notification_number = db.Column(db.String(100), nullable=False, index=True)
    total_vacancies = db.Column(db.Integer, nullable=True)
    vacancies_display = db.Column(db.String(100), default="Not Specified in Official Notification")
    educational_qualification = db.Column(db.String(220), nullable=False)
    min_age = db.Column(db.Integer, nullable=False, default=18)
    max_age = db.Column(db.Integer, nullable=False, default=30)
    age_cutoff_date = db.Column(db.Date, nullable=False)
    category_relaxations_json = db.Column(db.Text)
    required_certificates = db.Column(db.String(255))
    experience_required_years = db.Column(db.Float, nullable=False, default=0.0)
    nationality_condition = db.Column(db.String(150), default="Indian Citizen")
    physical_standards = db.Column(db.String(255))
    other_conditions = db.Column(db.Text)
    selection_process = db.Column(db.String(300))
    application_fee = db.Column(db.String(200))
    location = db.Column(db.String(150), default="All India")
    state_name = db.Column(db.String(100), default="All India", index=True)
    salary_pay_level = db.Column(db.String(120))
    salary_min_approx = db.Column(db.Integer, nullable=True)
    original_notification_date = db.Column(db.Date, nullable=True)
    application_start_date = db.Column(db.Date, nullable=False)
    application_last_date = db.Column(db.Date, nullable=False, index=True)
    exam_date = db.Column(db.Date, nullable=True, index=True)
    exam_date_display = db.Column(db.String(120), default="Not Specified in Official Notification")
    admit_card_date = db.Column(db.Date, nullable=True)
    answer_key_date = db.Column(db.Date, nullable=True)
    result_date = db.Column(db.Date, nullable=True)
    official_notification_url = db.Column(db.String(500), nullable=False)
    application_url = db.Column(db.String(500), nullable=False)
    source = db.Column(db.String(200), nullable=False)
    last_verified_date = db.Column(db.Date, nullable=False)
    last_verified_at = db.Column(db.DateTime, nullable=True)
    last_source_update = db.Column(db.DateTime, nullable=True)
    recruitment_status = db.Column(db.String(40), nullable=False, default="Application Open", index=True)
    verification_status = db.Column(db.String(40), nullable=False, default="Confirmed", server_default="Confirmed", index=True)  # Confirmed | Pending Review | Unverified | Conflicting | Outdated | Rejected
    is_archived = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false(), index=True)
    archived_at = db.Column(db.DateTime, nullable=True)
    revision_number = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    revision_note = db.Column(db.String(300))
    is_demo_data = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    source_org = db.relationship("GovernmentSource", back_populates="jobs")
    required_skill_links = db.relationship(
        "JobRequiredSkill",
        foreign_keys="JobRequiredSkill.government_job_id",
        back_populates="government_job",
        cascade="all, delete-orphan",
    )
    eligibility_rules = db.relationship(
        "GovernmentEligibilityRule",
        back_populates="government_job",
        cascade="all, delete-orphan",
    )
    revisions = db.relationship(
        "GovernmentJobRevision",
        back_populates="government_job",
        cascade="all, delete-orphan",
        order_by="GovernmentJobRevision.created_at.desc()",
    )

    def get_category_relaxations(self) -> dict:
        defaults = {"General": 0, "EWS": 0, "OBC": 3, "BC": 2, "MBC": 2, "SC": 5, "ST": 5, "PwD": 10}
        if not self.category_relaxations_json:
            return defaults
        try:
            loaded = json.loads(self.category_relaxations_json)
            for k, v in defaults.items():
                loaded.setdefault(k, v)
            return loaded
        except json.JSONDecodeError:
            return defaults

    def get_required_skills(self) -> list[str]:
        return [link.skill.name for link in self.required_skill_links if link.skill]


class GovernmentSyncLog(db.Model):
    """Audit log of government source adapter & scheduler synchronization runs."""

    __tablename__ = "government_sync_logs"

    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, db.ForeignKey("government_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    trigger_type = db.Column(db.String(40), nullable=False, default="scheduler")  # scheduler | manual | startup
    started_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    completed_at = db.Column(db.DateTime)
    status = db.Column(db.String(30), nullable=False, default="Success")  # Success | Partial | Failed | Unavailable
    records_discovered = db.Column(db.Integer, nullable=False, default=0)
    records_updated = db.Column(db.Integer, nullable=False, default=0)
    records_archived = db.Column(db.Integer, nullable=False, default=0)
    duplicates_skipped = db.Column(db.Integer, nullable=False, default=0)
    conflicts_detected = db.Column(db.Integer, nullable=False, default=0)
    details = db.Column(db.Text)

    source_org = db.relationship("GovernmentSource", back_populates="sync_logs")


class GovernmentJobRevision(db.Model):
    """Change history for government notification revisions, postponements, and conflicts."""

    __tablename__ = "government_job_revisions"

    id = db.Column(db.Integer, primary_key=True)
    government_job_id = db.Column(db.Integer, db.ForeignKey("government_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    changed_field = db.Column(db.String(80), nullable=False)
    old_value = db.Column(db.String(300))
    new_value = db.Column(db.String(300))
    change_reason = db.Column(db.String(300))
    changed_by = db.Column(db.String(100), default="System Scheduler")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    government_job = db.relationship("GovernmentJob", back_populates="revisions")


class JobRequiredSkill(db.Model):
    """Many-to-many link between private/government jobs and skills."""

    __tablename__ = "job_required_skills"

    id = db.Column(db.Integer, primary_key=True)
    job_sector = db.Column(db.String(20), nullable=False, default="private")
    private_job_id = db.Column(db.Integer, db.ForeignKey("private_jobs.id", ondelete="CASCADE"), nullable=True, index=True)
    government_job_id = db.Column(db.Integer, db.ForeignKey("government_jobs.id", ondelete="CASCADE"), nullable=True, index=True)
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    is_mandatory = db.Column(db.Boolean, nullable=False, default=True)
    weight = db.Column(db.Integer, nullable=False, default=1)

    private_job = db.relationship("PrivateJob", foreign_keys=[private_job_id], back_populates="required_skill_links")
    government_job = db.relationship("GovernmentJob", foreign_keys=[government_job_id], back_populates="required_skill_links")
    skill = db.relationship("Skill", back_populates="job_links")


class GovernmentEligibilityRule(db.Model):
    """Admin-configurable deterministic eligibility rules per government recruitment."""

    __tablename__ = "government_eligibility_rules"

    id = db.Column(db.Integer, primary_key=True)
    government_job_id = db.Column(db.Integer, db.ForeignKey("government_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_type = db.Column(db.String(40), nullable=False)  # qualification, age, category_relaxation, certificate, experience, other
    rule_key = db.Column(db.String(100), nullable=False)
    rule_value = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    is_mandatory = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    government_job = db.relationship("GovernmentJob", back_populates="eligibility_rules")
