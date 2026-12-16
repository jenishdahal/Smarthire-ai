from ..extensions import db
from .candidate import Skill
from .user import utcnow

JOB_STATUSES = ("draft", "active", "paused", "closed")
EMPLOYMENT_TYPES = ("Full-time", "Part-time", "Contract", "Internship", "Remote")


class JobSkill(db.Model):
    __tablename__ = "job_skills"
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True)
    is_required = db.Column(db.Boolean, nullable=False, default=True)
    skill = db.relationship("Skill", lazy="joined")


class Job(db.Model):
    __tablename__ = "jobs"
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    title = db.Column(db.String(200), nullable=False, index=True)
    department = db.Column(db.String(120))
    company = db.Column(db.String(160))
    description = db.Column(db.Text, nullable=False)
    min_experience_years = db.Column(db.Float)              # NULL = not specified
    required_education_level = db.Column(db.String(30))     # NULL = not specified
    required_education_field = db.Column(db.String(120))
    required_certifications = db.Column(db.JSON)            # list[str]
    location = db.Column(db.String(160))
    employment_type = db.Column(db.String(30))
    salary_range = db.Column(db.String(80))
    vacancies = db.Column(db.Integer, nullable=False, default=1)
    deadline = db.Column(db.Date)
    status = db.Column(db.String(12), nullable=False, default="draft", index=True)
    analysis = db.Column(db.JSON)                            # last NLP analysis (evidence)
    embedding = db.Column(db.JSON)
    embedding_hash = db.Column(db.String(64))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    skill_links = db.relationship("JobSkill", cascade="all, delete-orphan", lazy="selectin")
    matches = db.relationship("MatchResult", cascade="all, delete-orphan", back_populates="job", lazy="dynamic")
    owner = db.relationship("User", lazy="joined")

    __table_args__ = (
        db.CheckConstraint("status in ('draft','active','paused','closed')", name="ck_job_status"),
        db.CheckConstraint("vacancies >= 1", name="ck_job_vacancies"),
        db.CheckConstraint("min_experience_years is null or min_experience_years >= 0", name="ck_job_exp"),
    )

    @property
    def required_skills(self):
        return sorted((l.skill.name for l in self.skill_links if l.is_required), key=str.lower)

    @property
    def preferred_skills(self):
        return sorted((l.skill.name for l in self.skill_links if not l.is_required), key=str.lower)

    def set_skills(self, required, preferred):
        self.skill_links.clear()
        db.session.flush()
        seen = set()
        for names, flag in ((required, True), (preferred, False)):
            for n in names:
                n = (n or "").strip()
                if not n or n.lower() in seen:
                    continue
                seen.add(n.lower())
                sk = Skill.query.filter(db.func.lower(Skill.name) == n.lower()).first()
                if not sk:
                    sk = Skill(name=n)
                    db.session.add(sk)
                    db.session.flush()
                self.skill_links.append(JobSkill(skill=sk, is_required=flag))

    def semantic_text(self) -> str:
        from ..services.profile_text import job_semantic_text
        return job_semantic_text(self)
