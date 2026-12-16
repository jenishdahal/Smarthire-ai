from sqlalchemy import event

from ..extensions import db
from .user import utcnow

PROCESSING_STATES = ("pending", "parsed", "needs_ocr", "failed", "manual")
REVIEW_STATES = ("awaiting_review", "reviewed", "shortlisted", "on_hold")


class Skill(db.Model):
    __tablename__ = "skills"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True, index=True)
    category = db.Column(db.String(60))


class CandidateSkill(db.Model):
    __tablename__ = "candidate_skills"
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True)
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True)
    skill = db.relationship("Skill", lazy="joined")


class Education(db.Model):
    __tablename__ = "education_records"
    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    degree = db.Column(db.String(200))
    level = db.Column(db.String(30))  # high_school/diploma/bachelor/master/phd
    field = db.Column(db.String(200))
    institution = db.Column(db.String(200))
    year = db.Column(db.String(20))


class Experience(db.Model):
    __tablename__ = "experience_records"
    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(200))
    employer = db.Column(db.String(200))
    start_date = db.Column(db.String(30))
    end_date = db.Column(db.String(30))
    years = db.Column(db.Float)
    description = db.Column(db.Text)


class Certification(db.Model):
    __tablename__ = "certifications"
    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(250), nullable=False)


class Language(db.Model):
    __tablename__ = "languages"
    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)


class Candidate(db.Model):
    __tablename__ = "candidates"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    full_name = db.Column(db.String(160), index=True)
    email = db.Column(db.String(190), index=True)
    phone = db.Column(db.String(40))
    location = db.Column(db.String(160), index=True)
    summary = db.Column(db.Text)
    total_experience_years = db.Column(db.Float)          # NULL = unknown
    highest_education = db.Column(db.String(30), index=True)  # NULL = unknown

    resume_text = db.Column(db.Text)
    sections = db.Column(db.JSON)                          # {"summary":..,"experience":..,"skills":..,"education":..}
    resume_original_name = db.Column(db.String(255))
    resume_stored_name = db.Column(db.String(120))
    resume_hash = db.Column(db.String(64), index=True)
    resume_mime = db.Column(db.String(120))

    processing_status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    extraction_error = db.Column(db.Text)
    extraction_confidence = db.Column(db.JSON)             # {"name":"high","email":"high",...}
    manually_verified = db.Column(db.Boolean, nullable=False, default=False)
    review_status = db.Column(db.String(20), nullable=False, default="awaiting_review", index=True)

    embedding = db.Column(db.JSON)
    embedding_hash = db.Column(db.String(64))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    skill_links = db.relationship("CandidateSkill", cascade="all, delete-orphan", lazy="selectin")
    education = db.relationship("Education", cascade="all, delete-orphan", lazy="selectin", order_by="Education.id")
    experience = db.relationship("Experience", cascade="all, delete-orphan", lazy="selectin", order_by="Experience.id")
    certifications = db.relationship("Certification", cascade="all, delete-orphan", lazy="selectin")
    languages = db.relationship("Language", cascade="all, delete-orphan", lazy="selectin")
    matches = db.relationship("MatchResult", cascade="all, delete-orphan", back_populates="candidate", lazy="dynamic")
    owner = db.relationship("User", lazy="joined")

    __table_args__ = (
        db.CheckConstraint("total_experience_years is null or total_experience_years >= 0", name="ck_cand_exp"),
        db.CheckConstraint("processing_status in ('pending','parsed','needs_ocr','failed','manual')", name="ck_cand_proc"),
        db.CheckConstraint("review_status in ('awaiting_review','reviewed','shortlisted','on_hold')", name="ck_cand_review"),
    )

    @property
    def skill_names(self):
        return sorted((l.skill.name for l in self.skill_links if l.skill), key=str.lower)

    @property
    def display_name(self):
        return self.full_name or f"Unnamed candidate #{self.id}"

    def set_skills(self, names):
        existing = {l.skill.name.lower(): l for l in self.skill_links if l.skill}
        wanted = {}
        for n in names:
            n = (n or "").strip()
            if n:
                wanted.setdefault(n.lower(), n)
        for key, link in list(existing.items()):
            if key not in wanted:
                self.skill_links.remove(link)
        for key, n in wanted.items():
            if key in existing:
                continue
            sk = Skill.query.filter(db.func.lower(Skill.name) == key).first()
            if not sk:
                sk = Skill(name=n)
                db.session.add(sk)
                db.session.flush()
            self.skill_links.append(CandidateSkill(skill=sk))

    def semantic_text(self) -> str:
        """Job-relevant text only (no name, contact details, or location) used for embeddings."""
        from ..services.profile_text import candidate_semantic_text
        return candidate_semantic_text(self)
