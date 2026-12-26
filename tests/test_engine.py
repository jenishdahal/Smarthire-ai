"""Pure matching-engine tests with hand-computed expected values."""
import math

import pytest

from app.matching import engine as E


def test_weights_sum_to_one():
    assert math.isclose(sum(E.WEIGHTS.values()), 1.0)
    assert E.WEIGHTS == {"skill": 0.40, "semantic": 0.30, "experience": 0.20, "education": 0.10}


@pytest.mark.parametrize("s,m,x,e,expected", [
    (100, 100, 100, 100, 100.0), (0, 0, 0, 0, 0.0),
    (80, 60, 100, 50, 0.4 * 80 + 0.3 * 60 + 0.2 * 100 + 0.1 * 50),   # 75.0
    (50, 50, 50, 50, 50.0), (100, 0, 0, 0, 40.0), (0, 100, 0, 0, 30.0), (0, 0, 100, 0, 20.0), (0, 0, 0, 100, 10.0),
])
def test_weighted_formula_known_cases(s, m, x, e, expected):
    assert E.combine(s, m, x, e) == pytest.approx(expected, abs=0.01)


def test_combine_is_clamped():
    assert E.combine(500, 500, 500, 500) == 100.0
    assert E.combine(-5, float("nan"), None, "x") == 0.0


def test_skill_score_required_only():
    job = E.JobSpec(required_skills=["Python", "Flask", "MySQL", "Docker"])
    cand = E.CandidateSpec(skills=["python", "FLASK"])
    score, d = E.skill_score(job, cand)
    assert score == 50.0 and d["matched_required"] == ["Python", "Flask"] and d["missing_required"] == ["MySQL", "Docker"]


def test_skill_score_required_and_preferred_weighting():
    job = E.JobSpec(required_skills=["Python", "Flask"], preferred_skills=["Docker", "Git"])
    cand = E.CandidateSpec(skills=["Python", "Flask", "Docker"])
    score, _ = E.skill_score(job, cand)
    assert score == pytest.approx(100 * (0.8 * 1 + 0.2 * 0.5))  # 90


def test_related_skill_half_credit():
    job = E.JobSpec(required_skills=["Flask", "Python"])
    cand = E.CandidateSpec(skills=["Python", "Django"])
    rel = lambda s, pool: ["Django"] if s == "Flask" and "Django" in pool else []
    score, d = E.skill_score(job, cand, rel)
    assert score == 75.0 and d["related_required"] == {"Flask": ["Django"]} and d["missing_required"] == []


def test_skill_score_no_skills_listed_is_neutral_and_flagged():
    score, d = E.skill_score(E.JobSpec(), E.CandidateSpec(skills=["Python"]))
    assert score == E.NO_SKILLS_LISTED_SCORE and d["not_specified"]


@pytest.mark.parametrize("cos,expected", [(0.10, 0), (0.70, 200 / 3), (0.55, 50), (1.0, 100), (-0.5, 0), (None, 0), (float("nan"), 0), ("bad", 0)])
def test_semantic_mapping(cos, expected):
    assert E.semantic_score(cos) == pytest.approx(expected)


@pytest.mark.parametrize("req,act,expected,unknown", [
    (None, 3, 100, False), (0, None, 100, True), (3, 3, 100, False), (3, 10, 100, False),
    (4, 2, 50, False), (4, 0, 0, False), (3, None, E.UNKNOWN_EXPERIENCE_SCORE, True)])
def test_experience_scoring(req, act, expected, unknown):
    s, d = E.experience_score(req, act)
    assert s == pytest.approx(expected) and d["unknown"] is unknown


@pytest.mark.parametrize("req,have,expected", [
    (None, "bachelor", 100), ("bachelor", "master", 100), ("bachelor", "bachelor", 100), ("master", "bachelor", 60),
    ("phd", "bachelor", 30), ("phd", "high_school", 0), ("bachelor", None, E.UNKNOWN_EDUCATION_SCORE)])
def test_education_scoring(req, have, expected):
    assert E.education_score(req, None, have, [])[0] == pytest.approx(expected)


def test_education_field_cap():
    s, d = E.education_score("bachelor", "Design", "master", ["Computer Science"])
    assert s == 70 and "not found" in d["field_note"]
    assert E.education_score("bachelor", "Design", "master", ["Design"])[0] == 100


def test_score_pair_end_to_end_known_values():
    job = E.JobSpec(required_skills=["Python", "Flask"], min_experience_years=4, education_level="master")
    cand = E.CandidateSpec(skills=["Python"], experience_years=2, education_level="bachelor")
    r = E.score_pair(job, cand, cosine=0.55)
    # skill 50, semantic 50, experience 50, education 60 -> 20 + 15 + 10 + 6 = 51
    assert (r["skill_score"], r["semantic_score"], r["experience_score"], r["education_score"]) == (50, 50, 50, 60)
    assert r["final_score"] == 51.0
    assert r["missing_skills"] == ["Flask"] and any("Missing required" in g for g in r["gaps"])
    assert "0.40" in r["explanation"] and "51.00" in r["explanation"]


def test_rank_is_descending_and_deterministic():
    rs = [{"final_score": 50, "skill_score": 1, "candidate_id": 2}, {"final_score": 90, "skill_score": 1, "candidate_id": 3},
          {"final_score": 50, "skill_score": 1, "candidate_id": 1}]
    assert [r["candidate_id"] for r in E.rank(rs)] == [3, 1, 2]
