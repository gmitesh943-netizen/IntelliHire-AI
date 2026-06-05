"""
recommendation/routes.py
Flask Blueprint exposing job recommendation endpoints.

Routes:
  GET /recommend-jobs/<resume_id>           → JSON API
  GET /recommended-jobs/<resume_id>         → HTML page with recommendation cards
  GET /job-match/<resume_id>/<job_id>       → HTML detail page for a single match
"""
from flask import Blueprint, jsonify, render_template, request, abort, session, redirect, url_for

from .recommender import JobRecommender
from .search import parse_filters
from database.models import Job, Resume

recommendation_bp = Blueprint("recommendation", __name__)

# Singleton recommender instance (stateless between requests)
_recommender = JobRecommender()


@recommendation_bp.route("/recommend-jobs/<int:resume_id>", methods=["GET"])
def recommend_jobs_json(resume_id: int):
    """Return job recommendations as JSON.

    Optional query params:
      limit, location, min_salary, skills (comma-separated)
      job_id — if provided, return only that single job's match data
    """
    filters = parse_filters(request.args)
    single_job_id = request.args.get("job_id", type=int)

    try:
        recommendations = _recommender.recommend(resume_id, **filters)
    except Exception as exc:
        abort(400, description=str(exc))

    # If job_id filter requested, return just that match
    if single_job_id is not None:
        match = next((r for r in recommendations if r["job_id"] == single_job_id), None)
        if match is None:
            return jsonify({
                "error": f"No match found for job_id={single_job_id} and resume_id={resume_id}",
                "resume_id": resume_id,
                "job_id": single_job_id,
            }), 404

        # Load job for extra context
        job = Job.query.get(single_job_id)
        resume = Resume.query.get(resume_id)
        job_skills   = [s.strip() for s in (job.required_skills or "").split(",") if s.strip()] if job else []
        resume_text  = (resume.parsed_text or "").lower() if resume else ""
        matched = [s for s in job_skills if s.lower() in resume_text]
        missing = [s for s in job_skills if s.lower() not in resume_text]
        rank    = next((i + 1 for i, r in enumerate(recommendations) if r["job_id"] == single_job_id), None)

        return jsonify({
            "resume_id":        resume_id,
            "job_id":           single_job_id,
            "title":            match["title"],
            "description":      match["description"],
            "required_skills":  match["required_skills"],
            "match_percentage": match["match_percentage"],
            "confidence_score": match["confidence"],
            "rank":             rank,
            "total_matches":    len(recommendations),
            "skill_analysis": {
                "total_required": len(job_skills),
                "matched_count":  len(matched),
                "missing_count":  len(missing),
                "skill_overlap_pct": round(len(matched) / len(job_skills) * 100, 1) if job_skills else 0,
                "matched_skills": matched,
                "missing_skills": missing,
            }
        })

    # Default: return all recommendations
    return jsonify({
        "resume_id": resume_id,
        "total": len(recommendations),
        "recommendations": [
            {
                "job_id":           rec["job_id"],
                "title":            rec["title"],
                "description":      rec["description"],
                "required_skills":  rec["required_skills"],
                "match_percentage": rec["match_percentage"],
                "confidence_score": rec["confidence"],
            }
            for rec in recommendations
        ],
    })


@recommendation_bp.route("/recommended-jobs/<int:resume_id>", methods=["GET"])
def recommend_jobs_page(resume_id: int):
    """Render an HTML page with job recommendation cards."""
    if not session.get("user_id"):
        return redirect(url_for("auth.login"))

    filters = parse_filters(request.args)
    try:
        recommendations = _recommender.recommend(resume_id, **filters)
    except Exception as exc:
        abort(400, description=str(exc))

    return render_template(
        "recommendations.html",
        recommendations=recommendations,
        resume_id=resume_id,
        filters=filters,
        page_title="Job Recommendations",
    )


@recommendation_bp.route("/job-match/<int:resume_id>/<int:job_id>", methods=["GET"])
def job_match_detail(resume_id: int, job_id: int):
    """Render a detailed HTML page for a single resume ↔ job match."""
    if not session.get("user_id"):
        return redirect(url_for("auth.login"))

    # Load resume and job
    resume = Resume.query.get_or_404(resume_id)
    job    = Job.query.get_or_404(job_id)

    # Re-run recommender to get fresh score for this specific job
    try:
        all_recs = _recommender.recommend(resume_id, limit=50)
    except Exception as exc:
        abort(400, description=str(exc))

    # Find the specific match record
    match = next((r for r in all_recs if r["job_id"] == job_id), None)

    if match is None:
        # Job exists but had 0 similarity — build a minimal record
        match = {
            "job_id":           job.id,
            "title":            job.title,
            "description":      job.description,
            "required_skills":  job.required_skills,
            "match_percentage": 0.0,
            "confidence":       0.0,
        }

    # Build skill overlap info for the detail page
    job_skills    = [s.strip() for s in (job.required_skills or "").split(",") if s.strip()]
    resume_text   = (resume.parsed_text or "").lower()
    matched_skills  = [s for s in job_skills if s.lower() in resume_text]
    missing_skills  = [s for s in job_skills if s.lower() not in resume_text]

    # Rank position among all recommendations
    rank = next((i + 1 for i, r in enumerate(all_recs) if r["job_id"] == job_id), None)

    return render_template(
        "job_match_detail.html",
        match=match,
        job=job,
        resume=resume,
        job_skills=job_skills,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        rank=rank,
        total_recs=len(all_recs),
        page_title=f"Match Detail – {job.title}",
    )

