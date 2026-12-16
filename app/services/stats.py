"""Dashboard statistics – every figure is computed from database rows."""
from sqlalchemy import func

from ..extensions import db
from ..models import ActivityLog, Candidate, Job, MatchResult


def dashboard_stats(user) -> dict:
    cq = Candidate.query
    jq = Job.query
    mq = db.session.query(MatchResult).join(Candidate, MatchResult.candidate_id == Candidate.id)
    if not user.is_admin:
        cq = cq.filter(Candidate.created_by == user.id)
        jq = jq.filter(Job.created_by == user.id)
        mq = mq.filter(Candidate.created_by == user.id)

    total_candidates = cq.count()
    total_resumes = cq.filter(Candidate.stored_filename.isnot(None)).count()
    active_jobs = jq.filter(Job.status == "active").count()
    total_jobs = jq.count()
    total_matches = mq.count()
    avg = mq.with_entities(func.avg(MatchResult.final_score)).scalar()
    awaiting = cq.filter(Candidate.review_status == "pending").count()
    needs_ocr = cq.filter(Candidate.status == "needs_ocr").count()

    recent_candidates = cq.order_by(Candidate.created_at.desc(), Candidate.id.desc()).limit(5).all()
    recent_jobs = jq.order_by(Job.created_at.desc(), Job.id.desc()).limit(5).all()

    best = (mq.with_entities(MatchResult.candidate_id, func.max(MatchResult.final_score).label("best"))
            .group_by(MatchResult.candidate_id).order_by(func.max(MatchResult.final_score).desc()).limit(5).all())
    top_candidates = []
    for cid, score in best:
        cand = db.session.get(Candidate, cid)
        top = (MatchResult.query.filter_by(candidate_id=cid).order_by(MatchResult.final_score.desc()).first())
        top_candidates.append({"candidate": cand, "score": round(score, 1), "job": top.job if top else None})

    buckets = [0] * 5
    for (score,) in mq.with_entities(MatchResult.final_score).all():
        buckets[min(int(score // 20), 4)] += 1

    job_rows = (db.session.query(Job.id, Job.title, func.count(MatchResult.id), func.avg(MatchResult.final_score),
                                  func.sum(db.case((MatchResult.final_score >= 70, 1), else_=0)))
                .outerjoin(MatchResult, MatchResult.job_id == Job.id))
    if not user.is_admin:
        job_rows = job_rows.filter(Job.created_by == user.id)
    job_stats = [{"id": r[0], "title": r[1], "matched": int(r[2] or 0), "avg": round(r[3], 1) if r[3] is not None else None,
                  "strong": int(r[4] or 0)}
                 for r in job_rows.group_by(Job.id, Job.title).order_by(func.count(MatchResult.id).desc()).limit(8).all()]

    lq = ActivityLog.query
    if not user.is_admin:
        lq = lq.filter(ActivityLog.user_id == user.id)
    activity = lq.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(8).all()

    return {
        "total_candidates": total_candidates, "total_resumes": total_resumes, "active_jobs": active_jobs,
        "total_jobs": total_jobs, "total_matches": total_matches,
        "avg_score": round(avg, 1) if avg is not None else None, "awaiting_review": awaiting,
        "needs_ocr": needs_ocr, "recent_candidates": recent_candidates, "recent_jobs": recent_jobs,
        "top_candidates": top_candidates, "distribution": buckets,
        "distribution_labels": ["0-19", "20-39", "40-59", "60-79", "80-100"], "job_stats": job_stats,
        "activity": activity,
    }
