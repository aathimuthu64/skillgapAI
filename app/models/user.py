from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from app.extensions import db, login_manager


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    """Registered user account (Normal User or Administrator)."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user", index=True)  # 'user' | 'admin'
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    profile = db.relationship("UserProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    resumes = db.relationship("Resume", back_populates="user", cascade="all, delete-orphan", order_by="Resume.uploaded_at.desc()")
    educations = db.relationship("Education", back_populates="user", cascade="all, delete-orphan")
    user_skills = db.relationship("UserSkill", back_populates="user", cascade="all, delete-orphan")
    certifications = db.relationship("Certification", back_populates="user", cascade="all, delete-orphan")
    projects = db.relationship("Project", back_populates="user", cascade="all, delete-orphan")
    experiences = db.relationship("WorkExperience", back_populates="user", cascade="all, delete-orphan")
    job_matches = db.relationship("JobMatch", back_populates="user", cascade="all, delete-orphan")
    eligibility_results = db.relationship("EligibilityResult", back_populates="user", cascade="all, delete-orphan")
    skill_gap_reports = db.relationship("SkillGapReport", back_populates="user", cascade="all, delete-orphan")
    saved_jobs = db.relationship("SavedJob", back_populates="user", cascade="all, delete-orphan")
    notifications = db.relationship("Notification", back_populates="user", cascade="all, delete-orphan")

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def get_verified_skill_names(self) -> list[str]:
        return sorted({
            us.skill.name
            for us in self.user_skills
            if us.skill and us.is_verified and getattr(us, "verification_status", "Verified") == "Verified"
        })

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class UserProfile(db.Model):
    """Verified candidate profile details used by matching and eligibility engines."""

    __tablename__ = "user_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    phone = db.Column(db.String(30))
    date_of_birth = db.Column(db.Date)
    category = db.Column(db.String(20), default="General")  # General, OBC, SC, ST, EWS, PwD
    gender = db.Column(db.String(20))  # Male, Female, Other
    location = db.Column(db.String(150))
    highest_qualification = db.Column(db.String(150))
    specialization = db.Column(db.String(150))
    college_university = db.Column(db.String(200))
    graduation_year = db.Column(db.Integer)
    total_experience_years = db.Column(db.Float, nullable=False, default=0.0)
    preferred_job_sector = db.Column(db.String(30), default="Both")
    career_interests = db.Column(db.Text)
    has_community_certificate = db.Column(db.Boolean, nullable=False, default=False)
    has_ncl_certificate = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    has_educational_certificates = db.Column(db.Boolean, nullable=False, default=True)
    is_verified = db.Column(db.Boolean, nullable=False, default=False)
    address = db.Column(db.String(300))
    linkedin_url = db.Column(db.String(255))
    github_url = db.Column(db.String(255))
    languages_known = db.Column(db.String(255))
    summary = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="profile")


class Qualification(db.Model):
    """Master list of academic qualifications managed by Admin."""

    __tablename__ = "qualifications"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), unique=True, nullable=False)
    level_rank = db.Column(db.Integer, nullable=False, default=1)  # 1=10th, 2=12th/Diploma, 3=Bachelor, 4=Master, 5=PhD
    category = db.Column(db.String(80), nullable=False, default="Degree")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class Education(db.Model):
    """Academic qualification entries of a user."""

    __tablename__ = "education"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    degree = db.Column(db.String(150), nullable=False)
    specialization = db.Column(db.String(150))
    institution = db.Column(db.String(200))
    start_year = db.Column(db.Integer)
    graduation_year = db.Column(db.Integer)
    percentage_or_cgpa = db.Column(db.String(30))
    status = db.Column(db.String(30), default="Completed")
    is_verified = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="educations")


class Certification(db.Model):
    """Professional or academic certifications."""

    __tablename__ = "certifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    issuer = db.Column(db.String(180))
    training_type = db.Column(db.String(80))
    duration_or_date = db.Column(db.String(100))
    issue_year = db.Column(db.Integer)
    credential_url = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="certifications")


class Project(db.Model):
    """Academic or industry projects completed by the user."""

    __tablename__ = "projects"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    project_type = db.Column(db.String(40), default="Academic")
    technologies = db.Column(db.String(255))
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="projects")


class WorkExperience(db.Model):
    """Work/internship experience records."""

    __tablename__ = "work_experience"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_title = db.Column(db.String(180), nullable=False)
    organization = db.Column(db.String(180))
    duration_text = db.Column(db.String(100))
    years = db.Column(db.Float, nullable=False, default=0.0)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="experiences")
