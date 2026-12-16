from datetime import date, timedelta

import pytest

from app.extensions import db
from app.matching import service as msvc
from app.models import Candidate, Job, MatchResult, MatchRun
from app.services.sample_content import RELEVANCE, RESUMES
from tests.conftest import login


def job(title):
    return Job.query.filter_by(title=title).one()


def cand(name):
    return Candidate.query.filter_by(full_name=name).one()


def test_seed_creates_expected_data(seeded):
    assert Candidate.query.count() == len(RESUMES) and Job.query.count() == 6
    assert MatchResult.query.count() == len(RESUMES) * 6


def test_every_stored_score_satisfies_the_formula(seeded):
    for r in MatchResult.query.all():
        expected = round(0.4 * r.skill_score + 0.3 * r.semantic_score + 0.2 * r.experience_score + 0.1 * r.education_score, 2)
        assert r.final_score == pytest.approx(expected, abs=0.02)
        assert all(0 <= v <= 100 for v in (r.skill_score, r.semantic_score, r.experience_score, r.education_score, r.final_score))
        assert r.algorithm_version and r.model_name and r.calculated_at and r.explanation


def test_best_candidate_ranks_first_for_each_job(seeded):
    best = {"Python Developer": "Aarav Sharma", "Web Developer": "Rohan Karki", "Data Analyst": "Sneha Gurung",
            "Java Developer": "Bikash Adhikari", "UI/UX Designer": "Priya Singh", "Digital Marketing Specialist": "Daniel Foster"}
    for title, name in best.items():
        rows = MatchResult.query.filter_by(job_id=job(title).id).order_by(MatchResult.final_score.desc()).all()
        assert rows[0].candidate.full_name == name, title


def test_ranking_is_descending_and_consistent(seeded):
    j = job("Python Developer")
    first = [r.candidate_id for r in msvc.match_job(j, Candidate.query.all(), seeded.id)]
    second = [r.candidate_id for r in msvc.match_job(j, Candidate.query.all(), seeded.id)]
    assert first == second
    scores = [r.final_score for r in msvc.match_job(j, Candidate.query.all(), seeded.id)]
    assert scores == sorted(scores, reverse=True)
    assert MatchResult.query.filter_by(job_id=j.id).count() == len(RESUMES)  # upsert, no duplicates


def test_missing_skills_and_explanation_are_real(seeded):
    r = MatchResult.query.filter_by(job_id=job("Python Developer").id, candidate_id=cand("Bikash Adhikari").id).one()
    assert set(r.missing_skills) == {"Flask", "Python"}
    assert "Missing required skills" in " ".join(r.gaps) and f"{r.final_score:.2f}" in r.explanation


def test_related_skills_get_partial_credit(seeded):
    # Laura knows Django, not Flask: Flask counts as related for the Python job.
    r = MatchResult.query.filter_by(job_id=job("Python Developer").id, candidate_id=cand("Laura Mitchell").id).one()
    assert "Flask" in (r.related_skills or {}) and "Flask" not in r.missing_skills


def test_unknown_experience_uses_conservative_policy(seeded):
    c = cand("Mina Thapa"); c.total_experience_years = None; db.session.commit()
    r = msvc.match_job(job("Python Developer"), [c], seeded.id)[0]
    assert r.experience_score == 40.0 and r.details["experience"]["unknown"] is True
    assert any("could not be determined" in g for g in r.gaps)


def test_matching_ignores_name_and_contact_details(seeded):
    c = cand("Aarav Sharma"); j = job("Python Developer")
    before = msvc.match_job(j, [c], seeded.id)[0].final_score
    c.full_name, c.email, c.phone, c.location = "Zzz Qqq", "zzz@example.org", "+1 000", "Elsewhere"
    db.session.commit()
    assert msvc.match_job(j, [c], seeded.id)[0].final_score == before
    assert "Aarav" not in c.semantic_text() and "example" not in c.semantic_text()


def test_precision_recall_at_k_on_labelled_demo_data(seeded):
    """Sanity check on fictional, author-labelled data (NOT a real-world accuracy claim)."""
    for title, relevant in RELEVANCE.items():
        names = {k.replace("_", " ").title() for k in relevant}
        top = [r.candidate.full_name for r in MatchResult.query.filter_by(job_id=job(title).id).order_by(MatchResult.final_score.desc()).limit(len(names))]
        assert len(set(top) & names) / len(names) >= 0.5, title


def test_reverse_recommendations_only_active_jobs(seeded):
    c = cand("Priya Singh")
    jobs = Job.query.all()
    jobs[0].status = "closed"; jobs[1].status = "paused"; jobs[2].status = "draft"
    jobs[3].deadline = date.today() - timedelta(days=1)
    db.session.commit()
    active = msvc.active_jobs_query(Job.query).all()
    assert {j.id for j in active} == {jobs[4].id, jobs[5].id}
    rows = msvc.recommend_for_candidate(c, active, seeded.id)
    assert [r.job.title for r in rows][0] == "UI/UX Designer" and len(rows) == 2
    assert MatchRun.query.filter_by(kind="reverse").count() == 1


def test_embedding_cache_reused_and_invalidated(seeded):
    c = cand("Aarav Sharma")
    msvc.match_job(job("Python Developer"), [c], seeded.id)
    h1 = c.embedding_hash
    assert h1 and c.embedding
    msvc.match_job(job("Python Developer"), [c], seeded.id)
    assert c.embedding_hash == h1
    c.set_skills(["Python", "Kubernetes"]); db.session.commit()
    msvc.match_job(job("Python Developer"), [c], seeded.id)
    assert c.embedding_hash != h1


def test_semantic_similarity_is_higher_for_related_text(app):
    from app.matching.embeddings import get_embedder
    from app.matching.service import cosine
    emb = get_embedder(app.config)
    v = emb.encode(["python flask backend api developer", "python backend api developer with flask", "graphic designer branding photoshop"])
    assert cosine(v[0], v[1]) > cosine(v[0], v[2])


@pytest.mark.skipif(True, reason="Needs the all-MiniLM-L6-v2 model download (HuggingFace unreachable in the build sandbox); run manually where internet is available")
def test_sbert_semantics_real_model():
    from app.matching.embeddings import SbertEmbedder
    e = SbertEmbedder("sentence-transformers/all-MiniLM-L6-v2")
    a, b, c = e.encode(["software engineer", "developer who writes code", "chef who bakes bread"])
    assert float(a @ b) > float(a @ c)


def test_matching_pages_and_run(seeded, app):
    c = app.test_client(); login(c, "recruiter@smarthire.demo", "Demo12345")
    j = job("Python Developer")
    assert c.post(f"/matching/job/{j.id}/run", follow_redirects=True).status_code == 200
    page = c.get(f"/matching/job/{j.id}").get_data(as_text=True)
    assert "Aarav Sharma" in page
    ids = ",".join(str(cand(n).id) for n in ("Aarav Sharma", "Laura Mitchell", "Mina Thapa"))
    cmp_page = c.get(f"/matching/compare?job={j.id}&ids={ids}")
    assert cmp_page.status_code == 200 and b"Laura Mitchell" in cmp_page.data
    rid = MatchResult.query.filter_by(job_id=j.id).first().id
    ex = c.get(f"/matching/result/{rid}").get_data(as_text=True)
    assert "Component breakdown" in ex and "0.40" in ex
    csv = c.get(f"/matching/job/{j.id}/export.csv")
    assert csv.status_code == 200 and csv.data.startswith(b"Rank,Candidate")
    assert c.get(f"/matching/compare?job={j.id}&ids=1").status_code == 302


def test_candidate_recommendation_page(seeded, app):
    c = app.test_client(); login(c, "recruiter@smarthire.demo", "Demo12345")
    page = c.get(f"/candidates/{cand('Sneha Gurung').id}/recommendations").get_data(as_text=True)
    assert "Data Analyst" in page and "Recommended jobs for Sneha Gurung" in page
