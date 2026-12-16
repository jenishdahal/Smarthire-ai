from ..extensions import db
from .user import utcnow


class MatchRun(db.Model):
    """One completed matching operation (job→candidates ranking or candidate→jobs recommendation)."""
    __tablename__ = "match_runs"
    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(20), nullable=False, default="job_ranking")  # job_ranking | reverse | agent
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="SET NULL"))
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    pairs_scored = db.Column(db.Integer, nullable=False, default=0)
    average_score = db.Column(db.Float)
    runtime_ms = db.Column(db.Float)
    model_name = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)


class MatchResult(db.Model):
    __tablename__ = "match_results"
    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    run_id = db.Column(db.Integer, db.ForeignKey("match_runs.id", ondelete="SET NULL"))
    skill_score = db.Column(db.Float, nullable=False)
    semantic_score = db.Column(db.Float, nullable=False)
    experience_score = db.Column(db.Float, nullable=False)
    education_score = db.Column(db.Float, nullable=False)
    final_score = db.Column(db.Float, nullable=False, index=True)
    matched_skills = db.Column(db.JSON)
    missing_skills = db.Column(db.JSON)
    related_skills = db.Column(db.JSON)
    strengths = db.Column(db.JSON)
    gaps = db.Column(db.JSON)
    explanation = db.Column(db.Text)
    details = db.Column(db.JSON)       # tfidf, cosine, unknown flags, per-component notes
    algorithm_version = db.Column(db.String(30))
    model_name = db.Column(db.String(120))
    calculated_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    candidate = db.relationship("Candidate", back_populates="matches")
    job = db.relationship("Job", back_populates="matches")

    __table_args__ = (
        db.UniqueConstraint("candidate_id", "job_id", name="uq_match_pair"),
        db.CheckConstraint("final_score >= 0 and final_score <= 100", name="ck_match_final"),
    )
