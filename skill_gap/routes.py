"""
skill_gap/routes.py
Flask Blueprint exposing endpoints for the Skill Gap Analysis.
"""
import json
import logging
from flask import Blueprint, render_template, redirect, url_for, session, abort, request, flash

from database.models import Resume, Job, SkillGapAnalysis, db
from .service import generate_skill_gap_analysis

logger = logging.getLogger(__name__)

skill_gap_bp = Blueprint("skill_gap", __name__, url_prefix="/skill-gap")


@skill_gap_bp.route("/<int:resume_id>/<int:job_id>", methods=["GET"])
def skill_gap_detail(resume_id: int, job_id: int):
    """Render a detailed Skill Gap Analysis and roadmap page."""
    if not session.get("user_id"):
        return redirect(url_for("auth.login"))

    # Load resume and job
    resume = Resume.query.get_or_404(resume_id)
    job = Job.query.get_or_404(job_id)

    # Access control: user must own the resume, or be an admin
    if resume.user_id != session.get("user_id") and session.get("role") != "admin":
        abort(403)

    # Load or generate analysis
    try:
        analysis = generate_skill_gap_analysis(resume_id, job_id, force=False)
    except Exception as exc:
        logger.exception("Failed to load/generate Skill Gap Analysis: %s", exc)
        abort(500, description="Error creating Skill Gap Analysis.")

    # Deserialize JSON columns
    try:
        matching_skills = json.loads(analysis.matching_skills) if analysis.matching_skills else []
    except Exception:
        matching_skills = []

    try:
        missing_skills = json.loads(analysis.missing_skills) if analysis.missing_skills else []
    except Exception:
        missing_skills = []

    try:
        suggested_technologies = json.loads(analysis.suggested_technologies) if analysis.suggested_technologies else []
    except Exception:
        suggested_technologies = []

    # Calculate match metrics
    total_skills = len(matching_skills) + len(missing_skills)
    match_pct = round((len(matching_skills) / total_skills) * 100, 1) if total_skills > 0 else 0.0

    return render_template(
        "skill_gap_analysis.html",
        analysis=analysis,
        resume=resume,
        job=job,
        matching_skills=matching_skills,
        missing_skills=missing_skills,
        suggested_technologies=suggested_technologies,
        match_pct=match_pct,
        page_title=f"Skill Gap – {job.title}"
    )


@skill_gap_bp.route("/<int:resume_id>/<int:job_id>/reanalyze", methods=["POST"])
def reanalyze(resume_id: int, job_id: int):
    """Force-regenerate the Skill Gap Analysis and redirect to detail page."""
    if not session.get("user_id"):
        return redirect(url_for("auth.login"))

    # Load resume
    resume = Resume.query.get_or_404(resume_id)

    # Access control
    if resume.user_id != session.get("user_id") and session.get("role") != "admin":
        abort(403)

    # Force regenerate analysis
    try:
        generate_skill_gap_analysis(resume_id, job_id, force=True)
        flash("Skill Gap Analysis has been successfully refreshed!", "success")
    except Exception as exc:
        logger.exception("Failed to force-regenerate Skill Gap Analysis: %s", exc)
        flash("Failed to refresh analysis. Please try again.", "danger")

    return redirect(url_for("skill_gap.skill_gap_detail", resume_id=resume_id, job_id=job_id))
