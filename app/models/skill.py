from app.extensions import db
from app.models.user import utcnow


class Skill(db.Model):
    """Master normalized skills dictionary."""

    __tablename__ = "skills"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    category = db.Column(db.String(50), nullable=False, default="Technical Skill", index=True)
    description = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    synonyms = db.relationship("SkillSynonym", back_populates="skill", cascade="all, delete-orphan")
    user_skills = db.relationship("UserSkill", back_populates="skill", cascade="all, delete-orphan")
    job_links = db.relationship("JobRequiredSkill", back_populates="skill", cascade="all, delete-orphan")
    resources = db.relationship("LearningResource", back_populates="skill", cascade="all, delete-orphan")


class SkillSynonym(db.Model):
    """Synonym mappings for skill extraction normalization (e.g., JS -> JavaScript)."""

    __tablename__ = "skill_synonyms"

    id = db.Column(db.Integer, primary_key=True)
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    synonym = db.Column(db.String(120), unique=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    skill = db.relationship("Skill", back_populates="synonyms")


class UserSkill(db.Model):
    """Skills belonging to a candidate profile."""

    __tablename__ = "user_skills"
    __table_args__ = (db.UniqueConstraint("user_id", "skill_id", name="uq_user_skill"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    proficiency = db.Column(db.String(30), nullable=False, default="Intermediate")
    source = db.Column(db.String(80), nullable=False, default="Directly mentioned in resume")
    is_verified = db.Column(db.Boolean, nullable=False, default=True)
    verification_status = db.Column(db.String(30), nullable=False, default="Verified", server_default="Verified")  # Verified | Pending Verification | Rejected
    evidence_text = db.Column(db.String(300))
    confidence_level = db.Column(db.String(20), default="High")  # High | Medium | Low
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="user_skills")
    skill = db.relationship("Skill", back_populates="user_skills")


class LearningResource(db.Model):
    """Curated learning resources mapped to skills."""

    __tablename__ = "learning_resources"

    id = db.Column(db.Integer, primary_key=True)
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    provider = db.Column(db.String(120), nullable=False)
    resource_type = db.Column(db.String(40), nullable=False, default="Course")
    difficulty = db.Column(db.String(30), nullable=False, default="Beginner")
    url = db.Column(db.String(500), nullable=False)
    estimated_hours = db.Column(db.Integer, default=10)
    is_free = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    skill = db.relationship("Skill", back_populates="resources")
