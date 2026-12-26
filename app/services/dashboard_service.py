from sqlalchemy import case, func

from ..extensions import db
from ..models import ActivityLog, Candidate, Job, MatchResult, MatchRun
from .access import visible_candidates, visible_jobs


def build_dashboard(user):
    cq, jq = visible_candidates(user), visible_jobs(user)
    cand_ids = cq.with_entities(Candidate.id)
    job_ids = jq.with_entities(Job.id)
    mq = MatchResult.query.filter(MatchResult.candidate_id.in_(cand_ids), MatchResult.job_id.in_(job_ids))
    runs = MatchRun.query
    if not user.is_admin:
        runs = runs.filter(MatchRun.user_id == user.id)
    avg = db.session.query(func.avg(MatchResult.final_score)).filter(
        MatchResult.candidate_id.in_(cand_ids), MatchResult.job_id.in_(job_ids)).scalar()
    total_c = cq.count()
    stats = {
        "candidates": total_c,
        "resumes": cq.filter(Candidate.resume_stored_name.isnot(None)).count(),
        "active_jobs": jq.filter(Job.status == "active").count(),
        "total_jobs": jq.count(),
        "match_operations": runs.count(),
        "avg_score": round(avg, 1) if avg is not None else None,
        "awaiting_review": cq.filter(Candidate.review_status == "awaiting_review").count(),
        "needs_attention": cq.filter(Candidate.processing_status.in_(["needs_ocr", "failed"])).count(),
    }
    # score distribution (5 buckets)
    buckets = [0] * 5
    for (score,) in mq.with_entities(MatchResult.final_score).all():
        buckets[min(4, int(score // 20))] += 1
    labels = ["0-19", "20-39", "40-59", "60-79", "80-100"]
    # job-wise stats
    job_rows = (db.session.query(Job.id, Job.title, func.count(MatchResult.id), func.avg(MatchResult.final_score),
                                 func.sum(case((MatchResult.final_score >= 70, 1), else_=0)))
                .outerjoin(MatchResult, (MatchResult.job_id == Job.id) & MatchResult.candidate_id.in_(cand_ids))
                .filter(Job.id.in_(job_ids)).group_by(Job.id, Job.title).order_by(Job.id.desc()).limit(8).all())
    job_stats = [{"id": r[0], "title": r[1], "matched": r[2], "avg": round(r[3], 1) if r[3] is not None else None,
                  "strong": int(r[4] or 0)} for r in job_rows]
    top = (mq.join(Candidate, Candidate.id == MatchResult.candidate_id).join(Job, Job.id == MatchResult.job_id)
           .order_by(MatchResult.final_score.desc()).limit(6).all())
    review = {k: cq.filter(Candidate.review_status == k).count() for k in ("awaiting_review", "reviewed", "shortlisted", "on_hold")}
    aq = ActivityLog.query
    if not user.is_admin:
        aq = aq.filter(ActivityLog.user_id == user.id)
    return {
        "stats": stats,
        "recent_candidates": cq.order_by(Candidate.created_at.desc()).limit(5).all(),
        "recent_jobs": jq.order_by(Job.created_at.desc()).limit(5).all(),
        "top_matches": top,
        "awaiting": cq.filter(Candidate.review_status == "awaiting_review").order_by(Candidate.created_at.desc()).limit(5).all(),
        "activity": aq.order_by(ActivityLog.created_at.desc()).limit(8).all(),
        "job_stats": job_stats,
        "chart": {"dist_labels": labels, "dist_values": buckets,
                  "job_labels": [j["title"][:22] for j in job_stats], "job_avg": [j["avg"] or 0 for j in job_stats],
                  "job_matched": [j["matched"] for j in job_stats],
                  "review_labels": ["Awaiting review", "Reviewed", "Shortlisted", "On hold"],
                  "review_values": list(review.values())},
    }
