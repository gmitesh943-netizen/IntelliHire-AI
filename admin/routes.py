"""
Admin blueprint routes — dashboard, user CRUD, job CRUD, candidate/resume management,
analytics endpoints, and database maintenance utility routes.
"""
import logging
import os
import json
from datetime import datetime, timedelta, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, g, current_app
from sqlalchemy import func

from auth.decorators import admin_required
from database.db import db
from database.models import (
    User, Resume, Skill, Job, CandidateScore, Recommendation,
    CandidateProfile, AIAnalysis, CandidateRanking, RankHistory,
    ROLE_ADMIN, ROLE_CANDIDATE
)
from uploads.storage import delete_resume_file, get_absolute_path
from resume_parser.service import parse_and_store
from resume_parser.skill_extractor import extract_and_save_skills
from resume_parser.info_extractor import extract_and_save_profile
from ai_analysis.resume_analyzer import ResumeAnalyzer
from candidate_ranking.engine import RankingEngine
from ml_model import get_predictor
from security import escape_like, parse_int, sanitize_text, valid_choice

logger = logging.getLogger(__name__)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
_engine = RankingEngine()


# ---------------------------------------------------------------------------
# Dashboard Home
# ---------------------------------------------------------------------------
@admin_bp.route("/")
@admin_bp.route("/dashboard")
@admin_bp.route("/dashboard/")
@admin_required
def dashboard():
    """Admin Dashboard overview — key metrics and system health."""
    total_candidates = User.query.filter_by(role=ROLE_CANDIDATE).count()
    total_admins = User.query.filter_by(role=ROLE_ADMIN).count()
    total_resumes = Resume.query.count()
    total_jobs = Job.query.count()
    
    # Calculate averages
    avg_score_query = db.session.query(func.avg(CandidateRanking.total_score)).scalar()
    avg_score = round(avg_score_query, 1) if avg_score_query else 0.0

    shortlist_count = CandidateRanking.query.filter_by(is_shortlisted=True).distinct(CandidateRanking.resume_id).count()

    # Recent items for activity panels
    recent_resumes = Resume.query.order_by(Resume.uploaded_at.desc()).limit(5).all()
    recent_jobs = Job.query.order_by(Job.created_at.desc()).limit(5).all()
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()

    # System configurations
    db_engine = "MySQL" if current_app.config.get("SQLALCHEMY_DATABASE_URI", "").startswith("mysql") else "SQLite"
    uploads_dir = current_app.config.get("UPLOAD_FOLDER", "uploads")
    
    # Calculate uploads folder size
    uploads_size_bytes = 0
    if os.path.exists(uploads_dir):
        for root, dirs, files in os.walk(uploads_dir):
            for file in files:
                uploads_size_bytes += os.path.getsize(os.path.join(root, file))
    uploads_size_mb = round(uploads_size_bytes / (1024 * 1024), 2)

    return render_template(
        "admin/dashboard.html",
        page_title="Admin Dashboard",
        total_candidates=total_candidates,
        total_admins=total_admins,
        total_resumes=total_resumes,
        total_jobs=total_jobs,
        avg_score=avg_score,
        shortlist_count=shortlist_count,
        recent_resumes=recent_resumes,
        recent_jobs=recent_jobs,
        recent_users=recent_users,
        db_engine=db_engine,
        uploads_size_mb=uploads_size_mb,
    )


# ---------------------------------------------------------------------------
# Candidate Management
# ---------------------------------------------------------------------------
@admin_bp.route("/candidates")
@admin_required
def candidates():
    """Candidate Profiles overview and detail search/filter."""
    query = CandidateProfile.query.join(Resume)

    # ── Text search: name + email + education ────────────────────────────
    search = sanitize_text(request.args.get("search", ""), max_length=120)
    if search:
        query = query.filter(
            (CandidateProfile.name.ilike(f"%{escape_like(search)}%", escape="\\")) |
            (CandidateProfile.email.ilike(f"%{escape_like(search)}%", escape="\\")) |
            (CandidateProfile.education.ilike(f"%{escape_like(search)}%", escape="\\"))
        )

    # ── Experience range ─────────────────────────────────────────────────
    min_exp_raw = sanitize_text(request.args.get("min_experience", ""), max_length=4)
    if min_exp_raw:
        query = query.filter(CandidateProfile.experience >= parse_int(min_exp_raw, minimum=0, maximum=100))

    # ── Education keyword filter ─────────────────────────────────────────
    edu_filter = sanitize_text(request.args.get("edu_filter", ""), max_length=80)
    if edu_filter:
        query = query.filter(CandidateProfile.education.ilike(f"%{escape_like(edu_filter)}%", escape="\\"))

    profiles = query.all()

    # ── Enrich with score/ranking data ───────────────────────────────────
    min_ats_raw = sanitize_text(request.args.get("min_ats", ""), max_length=4)
    min_ats = parse_int(min_ats_raw, default=0, minimum=0, maximum=100) if min_ats_raw else 0

    candidates_list = []
    for profile in profiles:
        resume  = profile.resume
        ranking = CandidateRanking.query.filter_by(resume_id=resume.id).order_by(
            CandidateRanking.total_score.desc()).first()
        score   = CandidateScore.query.filter_by(resume_id=resume.id).first()

        # Apply ATS filter (post-join since CandidateScore is a different table)
        if min_ats and (not score or (score.ats_score or 0) < min_ats):
            continue

        candidates_list.append({
            "profile": profile,
            "resume":  resume,
            "ranking": ranking,
            "score":   score,
        })

    return render_template(
        "admin/candidates.html",
        page_title="Candidate Management",
        candidates=candidates_list,
        search=search,
        min_experience=min_exp_raw,
        min_ats=min_ats_raw,
        edu_filter=edu_filter,
    )



@admin_bp.route("/candidates/delete/<int:profile_id>", methods=["POST"])
@admin_required
def delete_candidate_profile(profile_id: int):
    """Delete candidate profile and cascade."""
    profile = db.session.get(CandidateProfile, profile_id)
    if not profile:
        flash("Candidate profile not found.", "danger")
        return redirect(url_for("admin.candidates"))

    name = profile.name or "Unknown Candidate"
    try:
        # Delete associated resume file and DB cascades
        if profile.resume:
            delete_resume_file(profile.resume)
        else:
            db.session.delete(profile)
            db.session.commit()
            
        flash(f"Candidate profile for '{name}' successfully deleted.", "info")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to delete profile: %s", e)
        flash(f"Failed to delete profile: {str(e)}", "danger")

    return redirect(url_for("admin.candidates"))



# ---------------------------------------------------------------------------
# Advanced Search System
# ---------------------------------------------------------------------------
@admin_bp.route("/search")
@admin_required
def search_candidates_page():
    """Render the advanced candidate search & filter page."""
    return render_template("admin/search.html", page_title="Advanced Search")


@admin_bp.route("/candidates/search")
@admin_required
def search_candidates():
    """
    AJAX JSON endpoint for dynamic candidate search with multi-filter support.
    Query params:
        q           — text search across name + email
        skill       — skill substring filter
        ats_min     — minimum ATS score (0-100)
        ats_max     — maximum ATS score (0-100)
        exp_min     — minimum experience (years)
        exp_max     — maximum experience (years)
        education   — education keyword filter
        role        — predicted ML role filter
        sort        — sort field: name|ats_score|ml_score|experience|total_score
        order       — asc|desc
        page        — page number (1-indexed)
        per_page    — results per page (default 12)
    """
    try:
        q         = sanitize_text(request.args.get("q", ""), max_length=120)
        skill     = sanitize_text(request.args.get("skill", ""), max_length=120)
        ats_min   = sanitize_text(request.args.get("ats_min", ""), max_length=4)
        ats_max   = sanitize_text(request.args.get("ats_max", ""), max_length=4)
        exp_min   = sanitize_text(request.args.get("exp_min", ""), max_length=4)
        exp_max   = sanitize_text(request.args.get("exp_max", ""), max_length=4)
        education = sanitize_text(request.args.get("education", ""), max_length=120)
        role      = sanitize_text(request.args.get("role", ""), max_length=80)
        sort      = valid_choice(request.args.get("sort", "name"), {"name", "ats_score", "ml_score", "experience", "total_score"}, "name")
        order     = valid_choice(request.args.get("order", "asc"), {"asc", "desc"}, "asc")
        page      = parse_int(request.args.get("page", 1), default=1, minimum=1, maximum=1000)
        per_page  = parse_int(request.args.get("per_page", 12), default=12, minimum=6, maximum=50)

        # Build base query joining all needed tables
        query = (
            db.session.query(CandidateProfile, Resume, CandidateScore, CandidateRanking)
            .join(Resume, CandidateProfile.resume_id == Resume.id)
            .outerjoin(CandidateScore, CandidateScore.resume_id == Resume.id)
            .outerjoin(
                CandidateRanking,
                (CandidateRanking.resume_id == Resume.id) &
                (CandidateRanking.id == db.session.query(
                    func.min(CandidateRanking.id)
                ).filter(CandidateRanking.resume_id == Resume.id).correlate(Resume).scalar_subquery())
            )
        )

        # ── Text search: name + email ────────────────────────────────────────
        if q:
            query = query.filter(
                (CandidateProfile.name.ilike(f"%{escape_like(q)}%", escape="\\")) |
                (CandidateProfile.email.ilike(f"%{escape_like(q)}%", escape="\\"))
            )

        # ── Skill filter via subquery ────────────────────────────────────────
        if skill:
            skill_sub = (
                db.session.query(Skill.resume_id)
                .filter(Skill.skill_name.ilike(f"%{escape_like(skill)}%", escape="\\"))
                .subquery()
            )
            query = query.filter(Resume.id.in_(skill_sub))

        # ── ATS score range ──────────────────────────────────────────────────
        if ats_min:
            query = query.filter(CandidateScore.ats_score >= parse_int(ats_min, default=0, minimum=0, maximum=100))
        if ats_max:
            query = query.filter(CandidateScore.ats_score <= parse_int(ats_max, default=100, minimum=0, maximum=100))

        # ── Experience range ─────────────────────────────────────────────────
        if exp_min:
            query = query.filter(CandidateProfile.experience >= parse_int(exp_min, default=0, minimum=0, maximum=100))
        if exp_max:
            query = query.filter(CandidateProfile.experience <= parse_int(exp_max, default=100, minimum=0, maximum=100))

        # ── Education keyword ────────────────────────────────────────────────
        if education:
            query = query.filter(CandidateProfile.education.ilike(f"%{escape_like(education)}%", escape="\\"))

        # ── Predicted role ───────────────────────────────────────────────────
        if role:
            query = query.filter(CandidateScore.predicted_role.ilike(f"%{escape_like(role)}%", escape="\\"))

        # ── Sorting ──────────────────────────────────────────────────────────
        SORT_MAP = {
            "name":        CandidateProfile.name,
            "ats_score":   CandidateScore.ats_score,
            "ml_score":    CandidateScore.ml_score,
            "experience":  CandidateProfile.experience,
            "total_score": CandidateRanking.total_score,
        }
        sort_col = SORT_MAP.get(sort, CandidateProfile.name)
        if order == "desc":
            query = query.order_by(sort_col.desc().nullslast())
        else:
            query = query.order_by(sort_col.asc().nullsfirst())

        # ── Pagination ───────────────────────────────────────────────────────
        total = query.count()
        pages = max(1, (total + per_page - 1) // per_page)
        page  = min(page, pages)
        results = query.offset((page - 1) * per_page).limit(per_page).all()

        # ── Serialize results ────────────────────────────────────────────────
        candidates = []
        for profile, resume, score, ranking in results:
            # Fetch skills for this resume
            skills = [s.skill_name for s in Skill.query.filter_by(resume_id=resume.id).all()]

            candidates.append({
                "id":               profile.id,
                "resume_id":        resume.id,
                "name":             profile.name or "Unknown",
                "email":            profile.email or "—",
                "phone":            profile.phone or "—",
                "experience":       profile.experience or 0,
                "education":        profile.education or "—",
                "certifications":   profile.certifications or "",
                "linkedin":         profile.linkedin or "",
                "github":           profile.github or "",
                "ats_score":        round(float(score.ats_score or 0), 1)  if score else 0,
                "ml_score":         round(float(score.ml_score or 0), 1)   if score else 0,
                "hiring_prob":      round(float(score.hiring_probability or 0), 1) if score else 0,
                "verdict":          score.verdict or "Unscored"             if score else "Unscored",
                "predicted_role":   score.predicted_role or "Unknown"      if score else "Unknown",
                "total_score":      round(float(ranking.total_score or 0), 1) if ranking else 0,
                "is_shortlisted":   ranking.is_shortlisted                  if ranking else False,
                "skills":           skills,
                "parsing_status":   resume.parsing_status,
                "uploaded_at":      resume.uploaded_at.strftime("%b %d, %Y"),
            })

        return jsonify({
            "success":   True,
            "candidates": candidates,
            "total":     total,
            "page":      page,
            "pages":     pages,
            "per_page":  per_page,
            "filters": {
                "q": q, "skill": skill,
                "ats_min": ats_min, "ats_max": ats_max,
                "exp_min": exp_min, "exp_max": exp_max,
                "education": education, "role": role,
                "sort": sort, "order": order,
            }
        })

    except Exception as e:
        logger.error("Search AJAX error: %s", e, exc_info=True)
        return jsonify({"success": False, "message": str(e)}), 500


@admin_bp.route("/candidates/search/facets")
@admin_required
def search_facets():
    """
    Return distinct filter values for populating search dropdowns:
      - roles   — distinct predicted ML roles
      - skills  — top 40 most common skills
      - educations — distinct education level keywords
    """
    try:
        roles_q = (
            db.session.query(CandidateScore.predicted_role)
            .filter(CandidateScore.predicted_role.isnot(None))
            .distinct()
            .order_by(CandidateScore.predicted_role)
            .all()
        )
        roles = [r[0] for r in roles_q if r[0]]

        skills_q = (
            db.session.query(Skill.skill_name, func.count(Skill.id).label("cnt"))
            .group_by(Skill.skill_name)
            .order_by(func.count(Skill.id).desc())
            .limit(40)
            .all()
        )
        skills = [s[0] for s in skills_q]

        edu_keywords = ["PhD", "Doctorate", "Master", "MBA", "Bachelor", "B.Sc", "B.Tech", "Diploma", "High School"]

        return jsonify({
            "success": True,
            "roles": roles,
            "skills": skills,
            "edu_keywords": edu_keywords,
        })

    except Exception as e:
        logger.error("Facets error: %s", e)
        return jsonify({"success": False, "message": str(e)}), 500


# ---------------------------------------------------------------------------
# Resume Management
# ---------------------------------------------------------------------------
@admin_bp.route("/resumes")
@admin_required
def resumes():
    """List and manage all resumes in the system."""
    query = Resume.query
    
    # Filter by search filename/candidate
    search = request.args.get("search", "").strip()
    if search:
        query = query.outerjoin(CandidateProfile).filter(
            (Resume.file_name.like(f"%{search}%")) |
            (CandidateProfile.name.like(f"%{search}%"))
        )
        
    status = request.args.get("status", "all")
    if status != "all":
        query = query.filter(Resume.parsing_status == status)

    resumes_list = query.order_by(Resume.uploaded_at.desc()).all()
    
    return render_template(
        "admin/resumes.html",
        page_title="Resume Management",
        resumes=resumes_list,
        search=search,
        selected_status=status
    )


@admin_bp.route("/resumes/view-parsed/<int:resume_id>")
@admin_required
def view_parsed_resume(resume_id: int):
    """Returns resume parsing metadata, parsed text, and extracted skills as JSON."""
    resume = db.session.get(Resume, resume_id)
    if not resume:
        return jsonify({"success": False, "message": "Resume not found"}), 404

    profile = resume.profile
    skills = [s.skill_name for s in resume.skills.all()]
    score = CandidateScore.query.filter_by(resume_id=resume.id).first()
    
    return jsonify({
        "success": True,
        "resume_id": resume.id,
        "filename": resume.file_name,
        "parsing_status": resume.parsing_status,
        "skill_status": resume.skill_extraction_status,
        "uploaded_at": resume.uploaded_at.strftime("%Y-%m-%d %H:%M:%S"),
        "parsed_text": resume.parsed_text or "No parsed text available.",
        "skills": skills,
        "profile": {
            "name": profile.name if profile else "Not Extracted",
            "email": profile.email if profile else "Not Extracted",
            "phone": profile.phone if profile else "Not Extracted",
            "education": profile.education if profile else "Not Extracted",
            "experience": profile.experience if profile else 0,
            "certifications": profile.certifications if profile else "None"
        },
        "score": {
            "ats_score": score.ats_score if score else 0.0,
            "ml_score": score.ml_score if score else 0.0,
            "hiring_probability": score.hiring_probability if score else 0.0,
            "predicted_role": score.predicted_role if score else "N/A"
        }
    })


@admin_bp.route("/resumes/reprocess/<int:resume_id>", methods=["POST"])
@admin_required
def reprocess_resume(resume_id: int):
    """Triggers complete parsing, entity extraction, AI analysis, scoring, and re-ranking for a resume."""
    resume = db.session.get(Resume, resume_id)
    if not resume:
        flash("Resume not found.", "danger")
        return redirect(url_for("admin.resumes"))

    try:
        # Step 1: File Parsing
        parse_ok, parse_msg = parse_and_store(resume.id, resume.user_id)
        if not parse_ok:
            flash(f"Reprocessing warning: Parsing failed ({parse_msg})", "warning")

        # Step 2: Skill Extraction
        if resume.parsed_text:
            extract_and_save_skills(resume.id)
            
        # Step 3: Contact/NER Profile Extraction
        extract_and_save_profile(resume.id)

        # Step 4: AI OpenAI Analysis (Try block to avoid failing on lack of API keys)
        ai_ok = False
        try:
            ai_ok, ai_msg = ResumeAnalyzer.analyze_and_store(resume.id)
        except Exception as e:
            logger.warning("OpenAI Analysis skipped or failed during admin re-process: %s", e)

        # Step 5: ML Score Prediction
        try:
            predictor = get_predictor()
            res = predictor.predict(resume.id)
            score = CandidateScore.query.filter_by(resume_id=resume.id).first()
            if not score:
                score = CandidateScore(resume_id=resume.id)
                db.session.add(score)
                
            ats_val = float(resume.ai_analysis.ats_score or 0.0) if resume.ai_analysis else 0.0
            score.ats_score = ats_val
            score.ml_score = res["ml_score"]
            score.hiring_probability = res["hiring_probability"]
            score.prediction_confidence = res["confidence_score"]
            score.verdict = res["verdict"]
            score.predicted_role = res.get("predicted_role")
            score.role_confidence = res.get("role_confidence", 0.0)
            db.session.commit()
        except Exception as e:
            logger.error("ML prediction fail during reprocess: %s", e)

        # Step 6: Recalculate rankings for all jobs
        jobs = Job.query.all()
        _engine.rank_candidates(None) # Global ranking
        for j in jobs:
            _engine.rank_candidates(j.id)

        flash(f"Resume '{resume.file_name}' fully reprocessed successfully!", "success")
    except Exception as e:
        db.session.rollback()
        logger.error("Reprocessing failed: %s", e)
        flash(f"Failed to reprocess resume: {str(e)}", "danger")

    return redirect(url_for("admin.resumes"))


@admin_bp.route("/resumes/delete/<int:resume_id>", methods=["POST"])
@admin_required
def delete_resume_admin(resume_id: int):
    """Delete resume record and file as admin."""
    resume = db.session.get(Resume, resume_id)
    if not resume:
        flash("Resume not found.", "danger")
        return redirect(url_for("admin.resumes"))

    file_name = resume.file_name
    try:
        delete_resume_file(resume)
        # Recalculate rankings
        jobs = Job.query.all()
        _engine.rank_candidates(None)
        for j in jobs:
            _engine.rank_candidates(j.id)
            
        flash(f"Resume '{file_name}' and all its extracted records successfully deleted.", "info")
    except Exception as e:
        logger.error("Admin deletion failed: %s", e)
        flash("Failed to delete resume.", "danger")

    return redirect(url_for("admin.resumes"))


@admin_bp.route("/resumes/download/<int:resume_id>")
@admin_required
def download_resume(resume_id: int):
    """Download resume file directly."""
    resume = db.session.get(Resume, resume_id)
    if not resume:
        flash("Resume not found.", "danger")
        return redirect(url_for("admin.resumes"))

    try:
        abs_path = get_absolute_path(resume.file_path)
        directory = abs_path.parent
        filename = abs_path.name
        return send_from_directory(directory, filename, as_attachment=True, download_name=resume.file_name)
    except Exception as e:
        logger.error("File download error: %s", e)
        flash("File download failed. The file may have been moved or deleted.", "danger")
        return redirect(url_for("admin.resumes"))


# ---------------------------------------------------------------------------
# Job Management CRUD
# ---------------------------------------------------------------------------
@admin_bp.route("/jobs")
@admin_required
def jobs():
    """Job openings panel listing all active vacancies."""
    jobs_list = Job.query.order_by(Job.title.asc()).all()
    
    # Calculate applicants count for each job
    job_stats = []
    for job in jobs_list:
        applicants = CandidateRanking.query.filter_by(job_id=job.id).count()
        shortlisted = CandidateRanking.query.filter_by(job_id=job.id, is_shortlisted=True).count()
        job_stats.append({
            "job": job,
            "applicants": applicants,
            "shortlisted": shortlisted
        })
        
    return render_template(
        "admin/jobs.html",
        page_title="Job Postings",
        jobs=job_stats
    )


@admin_bp.route("/jobs/add", methods=["POST"])
@admin_required
def add_job():
    """Create a new job posting and trigger ranking for it."""
    title = sanitize_text(request.form.get("title", ""), max_length=200)
    description = sanitize_text(request.form.get("description", ""), max_length=5000, allow_newlines=True, collapse_whitespace=False)
    required_skills = sanitize_text(request.form.get("required_skills", ""), max_length=500)

    if not title or not description or not required_skills:
        flash("Please fill out all required fields.", "warning")
        return redirect(url_for("admin.jobs"))

    try:
        job = Job(title=title, description=description, required_skills=required_skills)
        db.session.add(job)
        db.session.commit()
        
        # Trigger ranking engine to pair candidate scores with the new job listing
        _engine.rank_candidates(job.id)
        
        flash(f"Job posting '{title}' created successfully!", "success")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to create job: %s", e)
        flash("Failed to create job posting.", "danger")

    return redirect(url_for("admin.jobs"))


@admin_bp.route("/jobs/edit/<int:job_id>", methods=["POST"])
@admin_required
def edit_job(job_id: int):
    """Edit an existing job posting and re-calculate rankings."""
    job = db.session.get(Job, job_id)
    if not job:
        flash("Job posting not found.", "danger")
        return redirect(url_for("admin.jobs"))

    title = sanitize_text(request.form.get("title", ""), max_length=200)
    description = sanitize_text(request.form.get("description", ""), max_length=5000, allow_newlines=True, collapse_whitespace=False)
    required_skills = sanitize_text(request.form.get("required_skills", ""), max_length=500)

    if not title or not description or not required_skills:
        flash("Please fill out all required fields.", "warning")
        return redirect(url_for("admin.jobs"))

    try:
        job.title = title
        job.description = description
        job.required_skills = required_skills
        db.session.commit()

        # Recalculate rankings for this job
        _engine.rank_candidates(job.id)

        flash(f"Job posting '{title}' updated successfully!", "success")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to edit job: %s", e)
        flash("Failed to update job posting.", "danger")

    return redirect(url_for("admin.jobs"))


@admin_bp.route("/jobs/delete/<int:job_id>", methods=["POST"])
@admin_required
def delete_job(job_id: int):
    """Delete job opening (cascades to CandidateRanking and Recommendation)."""
    job = db.session.get(Job, job_id)
    if not job:
        flash("Job posting not found.", "danger")
        return redirect(url_for("admin.jobs"))

    title = job.title
    try:
        db.session.delete(job)
        db.session.commit()
        flash(f"Job posting '{title}' deleted successfully.", "info")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to delete job: %s", e)
        flash("Failed to delete job posting.", "danger")

    return redirect(url_for("admin.jobs"))


# ---------------------------------------------------------------------------
# Recommendation & Ranking Management
# ---------------------------------------------------------------------------
@admin_bp.route("/recommendations")
@admin_required
def recommendations():
    """List matches and system recommendation records."""
    jobs = Job.query.order_by(Job.title.asc()).all()
    
    # Filter by specific Job
    selected_job_id = sanitize_text(request.args.get("job_id", "all"), max_length=20)
    
    query = CandidateRanking.query
    if selected_job_id != "all" and selected_job_id != "global":
        try:
            query = query.filter_by(job_id=int(selected_job_id))
        except ValueError:
            pass
    elif selected_job_id == "global":
        query = query.filter_by(job_id=None)

    rankings = query.order_by(CandidateRanking.total_score.desc()).all()

    return render_template(
        "admin/recommendations.html",
        page_title="Recommendation Management",
        rankings=rankings,
        jobs=jobs,
        selected_job_id=selected_job_id
    )


@admin_bp.route("/recommendations/recalculate", methods=["POST"])
@admin_required
def recalculate_recommendations():
    """Force ranking engine calculation across all jobs."""
    try:
        jobs = Job.query.all()
        # Recalculate global scores
        _engine.rank_candidates(None)
        
        # Recalculate scores for each job posting
        for job in jobs:
            _engine.rank_candidates(job.id)

        # Ensure recommendation links are synchronized
        # We can seed recommendation table directly from rankings
        all_rankings = CandidateRanking.query.all()
        for rank in all_rankings:
            if rank.job_id:
                rec = Recommendation.query.filter_by(resume_id=rank.resume_id, job_id=rank.job_id).first()
                if not rec:
                    rec = Recommendation(resume_id=rank.resume_id, job_id=rank.job_id)
                    db.session.add(rec)
                rec.match_percentage = rank.skills_match
        db.session.commit()

        flash("All recommendation mappings and candidate rankings recalculated successfully!", "success")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to recalculate: %s", e)
        flash(f"Recalculation error: {str(e)}", "danger")

    return redirect(url_for("admin.recommendations"))


@admin_bp.route("/recommendations/delete/<int:ranking_id>", methods=["POST"])
@admin_required
def delete_recommendation(ranking_id: int):
    """Delete a candidate ranking record."""
    ranking = db.session.get(CandidateRanking, ranking_id)
    if not ranking:
        flash("Record not found.", "danger")
        return redirect(url_for("admin.recommendations"))

    try:
        # Also remove recommendation table link
        if ranking.job_id:
            rec = Recommendation.query.filter_by(resume_id=ranking.resume_id, job_id=ranking.job_id).first()
            if rec:
                db.session.delete(rec)
                
        db.session.delete(ranking)
        db.session.commit()
        flash("Ranking record removed successfully.", "info")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to delete ranking: %s", e)
        flash("Failed to delete ranking.", "danger")

    return redirect(url_for("admin.recommendations"))


# ---------------------------------------------------------------------------
# Analytics & Chart Data JSON feed
@admin_bp.route("/analytics")
@admin_required
def analytics():
    """Render beautiful systems metrics and candidate distributions dashboard."""
    return render_template("admin/analytics.html", page_title="Analytics Dashboard")


@admin_bp.route("/analytics/data")
@admin_required
def analytics_data():
    """Expose JSON statistics feed for rendering graphical Chart.js plots."""
    try:
        today = datetime.now(timezone.utc).date()

        # ── 1. Monthly Upload Trends (last 12 months) ─────────────────────────
        monthly_trends = {}
        for i in range(11, -1, -1):
            month_offset = today.month - i
            year_offset = today.year + (month_offset - 1) // 12
            month = ((month_offset - 1) % 12) + 1
            label = datetime(year_offset, month, 1).strftime("%b %Y")
            monthly_trends[label] = {"resumes": 0, "candidates": 0}

        all_resumes = Resume.query.all()
        for r in all_resumes:
            label = r.uploaded_at.strftime("%b %Y")
            if label in monthly_trends:
                monthly_trends[label]["resumes"] += 1

        all_profiles = CandidateProfile.query.join(Resume).all()
        for p in all_profiles:
            label = p.resume.uploaded_at.strftime("%b %Y")
            if label in monthly_trends:
                monthly_trends[label]["candidates"] += 1

        trend_labels = list(monthly_trends.keys())
        trend_resumes = [v["resumes"] for v in monthly_trends.values()]
        trend_candidates = [v["candidates"] for v in monthly_trends.values()]

        # ── 2. ATS Score Distribution ──────────────────────────────────────────
        ats_scores = db.session.query(CandidateScore.ats_score).all()
        ats_bins = {"0-20": 0, "21-40": 0, "41-60": 0, "61-80": 0, "81-100": 0}
        for (ats,) in ats_scores:
            val = float(ats or 0)
            if val <= 20:
                ats_bins["0-20"] += 1
            elif val <= 40:
                ats_bins["21-40"] += 1
            elif val <= 60:
                ats_bins["41-60"] += 1
            elif val <= 80:
                ats_bins["61-80"] += 1
            else:
                ats_bins["81-100"] += 1

        ats_avg = round(db.session.query(func.avg(CandidateScore.ats_score)).scalar() or 0, 1)

        # ── 3. ML Score Distribution ───────────────────────────────────────────
        ml_scores = db.session.query(CandidateScore.ml_score).all()
        ml_bins = {"0-20": 0, "21-40": 0, "41-60": 0, "61-80": 0, "81-100": 0}
        for (ml,) in ml_scores:
            val = float(ml or 0)
            if val <= 20:
                ml_bins["0-20"] += 1
            elif val <= 40:
                ml_bins["21-40"] += 1
            elif val <= 60:
                ml_bins["41-60"] += 1
            elif val <= 80:
                ml_bins["61-80"] += 1
            else:
                ml_bins["81-100"] += 1

        ml_avg = round(db.session.query(func.avg(CandidateScore.ml_score)).scalar() or 0, 1)

        # ── 4. Total Score Distribution ────────────────────────────────────────
        total_scores = CandidateRanking.query.all()
        score_bins = {"0-29": 0, "30-49": 0, "50-69": 0, "70-89": 0, "90-100": 0}
        for s in total_scores:
            val = float(s.total_score or 0)
            if val < 30:
                score_bins["0-29"] += 1
            elif val < 50:
                score_bins["30-49"] += 1
            elif val < 70:
                score_bins["50-69"] += 1
            elif val < 90:
                score_bins["70-89"] += 1
            else:
                score_bins["90-100"] += 1

        total_avg = round(db.session.query(func.avg(CandidateRanking.total_score)).scalar() or 0, 1)

        # ── 5. Top 12 Skills Frequency ─────────────────────────────────────────
        all_skills_q = (
            db.session.query(Skill.skill_name, func.count(Skill.id).label("cnt"))
            .group_by(Skill.skill_name)
            .order_by(func.count(Skill.id).desc())
            .limit(12)
            .all()
        )
        skills_labels = [s[0] for s in all_skills_q]
        skills_values = [s[1] for s in all_skills_q]
        total_skills_count = db.session.query(func.count(Skill.id)).scalar() or 0
        unique_skills_count = db.session.query(func.count(func.distinct(Skill.skill_name))).scalar() or 0

        # ── 6. Resume Status Breakdown ─────────────────────────────────────────
        resume_status = db.session.query(
            Resume.parsing_status, func.count(Resume.id)
        ).group_by(Resume.parsing_status).all()
        res_status_labels = [r[0].capitalize() if r[0] else "Unknown" for r in resume_status]
        res_status_values = [r[1] for r in resume_status]
        total_resumes = Resume.query.count()

        # ── 7. Candidate Experience Distribution ───────────────────────────────
        profiles = CandidateProfile.query.all()
        exp_bins = {"0-1 Yrs": 0, "2-3 Yrs": 0, "4-5 Yrs": 0, "6-9 Yrs": 0, "10+ Yrs": 0}
        for p in profiles:
            yrs = p.experience or 0
            if yrs <= 1:
                exp_bins["0-1 Yrs"] += 1
            elif yrs <= 3:
                exp_bins["2-3 Yrs"] += 1
            elif yrs <= 5:
                exp_bins["4-5 Yrs"] += 1
            elif yrs <= 9:
                exp_bins["6-9 Yrs"] += 1
            else:
                exp_bins["10+ Yrs"] += 1
                
        exp_labels = list(exp_bins.keys())
        exp_values = list(exp_bins.values())
        exp_avg = round(db.session.query(func.avg(CandidateProfile.experience)).scalar() or 0, 1)

        # ── 8. Shortlist Ratio ─────────────────────────────────────────────────
        total_rankings = CandidateRanking.query.distinct(CandidateRanking.resume_id).count()
        shortlisted_rankings = CandidateRanking.query.filter_by(is_shortlisted=True).distinct(CandidateRanking.resume_id).count()
        non_shortlisted = max(0, total_rankings - shortlisted_rankings)
        shortlist_values = [shortlisted_rankings, non_shortlisted]

        # ── 9. Hiring Verdict Breakdown ────────────────────────────────────────
        verdict_q = (
            db.session.query(CandidateScore.verdict, func.count(CandidateScore.id))
            .group_by(CandidateScore.verdict)
            .all()
        )
        verdict_labels = [v[0] if v[0] else "Unknown" for v in verdict_q]
        verdict_values = [v[1] for v in verdict_q]

        # ── 10. Job Categories (Predicted Job Role Distribution) ───────────────
        role_q = (
            db.session.query(CandidateScore.predicted_role, func.count(CandidateScore.id))
            .filter(CandidateScore.predicted_role.isnot(None))
            .group_by(CandidateScore.predicted_role)
            .all()
        )
        role_labels = [r[0] for r in role_q]
        role_values = [r[1] for r in role_q]

        # Averages for KPI strip
        total_candidates = User.query.filter_by(role=ROLE_CANDIDATE).count()
        total_jobs = Job.query.count()
        avg_hire_prob = round(db.session.query(func.avg(CandidateScore.hiring_probability)).scalar() or 0, 1)

        kpi_data = {
            "total_candidates": total_candidates,
            "total_resumes": total_resumes,
            "total_jobs": total_jobs,
            "shortlisted": shortlisted_rankings,
            "unique_skills": unique_skills_count,
            "avg_ats": ats_avg,
            "avg_ml": ml_avg,
            "avg_total": total_avg,
            "avg_experience": exp_avg,
            "avg_hire_prob": avg_hire_prob
        }

        return jsonify({
            "success": True,
            "kpi": kpi_data,
            "monthly_trends": {
                "labels": trend_labels,
                "resumes": trend_resumes,
                "candidates": trend_candidates
            },
            "experience": {
                "labels": exp_labels,
                "values": exp_values,
                "avg": exp_avg
            },
            "shortlist": {
                "labels": ["Shortlisted", "Regular"],
                "values": shortlist_values
            },
            "verdicts": {
                "labels": verdict_labels,
                "values": verdict_values
            },
            "resume_status": {
                "labels": res_status_labels,
                "values": res_status_values
            },
            "score_distribution": {
                "labels": list(score_bins.keys()),
                "values": list(score_bins.values())
            },
            "ats_distribution": {
                "labels": list(ats_bins.keys()),
                "values": list(ats_bins.values()),
                "avg": ats_avg
            },
            "ml_distribution": {
                "labels": list(ml_bins.keys()),
                "values": list(ml_bins.values()),
                "avg": ml_avg
            },
            "skills": {
                "labels": skills_labels,
                "values": skills_values
            },
            "job_categories": {
                "labels": role_labels,
                "values": role_values
            }
        })
    except Exception as e:
        logger.error("Failed to compile analytics feed: %s", e)
        return jsonify({"success": False, "message": str(e)}), 500




# ---------------------------------------------------------------------------
# User Account Management CRUD
# ---------------------------------------------------------------------------
@admin_bp.route("/users")
@admin_required
def users():
    """List user accounts and filter/search users."""
    search = sanitize_text(request.args.get("search", ""), max_length=120)
    role = valid_choice(request.args.get("role", "all"), {"all", ROLE_ADMIN, ROLE_CANDIDATE}, "all")
    
    query = User.query
    if search:
        query = query.filter(
            (User.full_name.like(f"%{escape_like(search)}%", escape="\\")) |
            (User.email.like(f"%{escape_like(search)}%", escape="\\"))
        )
    if role != "all":
        query = query.filter_by(role=role)
        
    users_list = query.order_by(User.full_name.asc()).all()
    
    # Calculate stats per user
    user_records = []
    for u in users_list:
        res_count = Resume.query.filter_by(user_id=u.id).count()
        user_records.append({
            "user": u,
            "resumes_count": res_count
        })
        
    return render_template(
        "admin/users.html",
        page_title="User Management",
        users=user_records,
        search=search,
        selected_role=role
    )


@admin_bp.route("/users/add", methods=["POST"])
@admin_required
def add_user():
    """Manually add a new candidate or administrator user."""
    full_name = sanitize_text(request.form.get("full_name", ""), max_length=120)
    email = sanitize_text(request.form.get("email", ""), max_length=255).lower()
    password = request.form.get("password", "")
    role = valid_choice(request.form.get("role", ROLE_CANDIDATE), {ROLE_ADMIN, ROLE_CANDIDATE}, ROLE_CANDIDATE)

    if not full_name or not email or not password or not role:
        flash("All registration fields are required.", "warning")
        return redirect(url_for("admin.users"))

    # Email duplicates check
    existing = User.query.filter_by(email=email).first()
    if existing:
        flash(f"User email '{email}' is already registered in the system.", "danger")
        return redirect(url_for("admin.users"))

    try:
        user = User(full_name=full_name, email=email, role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash(f"User account '{full_name}' ({role}) created successfully!", "success")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to add user: %s", e)
        flash("Failed to create user account.", "danger")

    return redirect(url_for("admin.users"))


@admin_bp.route("/users/edit/<int:user_id>", methods=["POST"])
@admin_required
def edit_user(user_id: int):
    """Update basic user profile details and role."""
    user = db.session.get(User, user_id)
    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("admin.users"))

    full_name = sanitize_text(request.form.get("full_name", ""), max_length=120)
    email = sanitize_text(request.form.get("email", ""), max_length=255).lower()
    role = valid_choice(request.form.get("role", ROLE_CANDIDATE), {ROLE_ADMIN, ROLE_CANDIDATE}, ROLE_CANDIDATE)

    if not full_name or not email or not role:
        flash("Required fields cannot be empty.", "warning")
        return redirect(url_for("admin.users"))

    # Duplicates check if email changing
    if email != user.email:
        existing = User.query.filter_by(email=email).first()
        if existing:
            flash(f"Email '{email}' is already in use by another account.", "danger")
            return redirect(url_for("admin.users"))

    try:
        user.full_name = full_name
        user.email = email
        
        # Self-demotion guard
        if user.id == g.current_user.id and role != ROLE_ADMIN:
            flash("Demoting yourself from administrator is not allowed.", "warning")
        else:
            user.role = role
            
        db.session.commit()
        flash("User profile details updated successfully.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to update user: %s", e)
        flash("Failed to update user profile.", "danger")

    return redirect(url_for("admin.users"))


@admin_bp.route("/users/reset-password/<int:user_id>", methods=["POST"])
@admin_required
def reset_password(user_id: int):
    """Force reset a user's password."""
    user = db.session.get(User, user_id)
    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("admin.users"))

    new_password = request.form.get("password", "")
    if not new_password:
        flash("Password cannot be blank.", "warning")
        return redirect(url_for("admin.users"))

    try:
        user.set_password(new_password)
        db.session.commit()
        flash(f"Password reset successfully for user '{user.full_name}'.", "success")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to reset password: %s", e)
        flash("Failed to reset password.", "danger")

    return redirect(url_for("admin.users"))


@admin_bp.route("/users/delete/<int:user_id>", methods=["POST"])
@admin_required
def delete_user(user_id: int):
    """Delete a user account and purge all their uploaded resumes & scores."""
    user = db.session.get(User, user_id)
    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("admin.users"))

    if user.id == g.current_user.id:
        flash("Deleting your own active administrator account is prohibited.", "danger")
        return redirect(url_for("admin.users"))

    name = user.full_name
    try:
        # Purge their resumes from storage
        resumes = Resume.query.filter_by(user_id=user.id).all()
        for r in resumes:
            delete_resume_file(r) # Deletes file + resume record

        db.session.delete(user)
        db.session.commit()
        
        # Trigger recalculation of rankings
        _engine.rank_candidates(None)
        for j in Job.query.all():
            _engine.rank_candidates(j.id)
            
        flash(f"User account '{name}' and all associated files deleted successfully.", "info")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to delete user: %s", e)
        flash("Failed to delete user account.", "danger")

    return redirect(url_for("admin.users"))


# ---------------------------------------------------------------------------
# Settings & Maintenance
# ---------------------------------------------------------------------------
@admin_bp.route("/settings")
@admin_required
def settings():
    """Display platform settings and maintenance dashboard."""
    # Get table row counts
    counts = {
        "users": User.query.count(),
        "resumes": Resume.query.count(),
        "skills": Skill.query.count(),
        "jobs": Job.query.count(),
        "scores": CandidateScore.query.count(),
        "rankings": CandidateRanking.query.count(),
        "history": RankHistory.query.count()
    }
    
    # Check env credentials configs
    admin_email_configured = "Yes" if os.environ.get("ADMIN_EMAIL") else "No (Using defaults)"
    db_uri_configured = "Yes" if os.environ.get("DATABASE_URL") else "No (Using defaults)"

    return render_template(
        "admin/settings.html",
        page_title="System Settings",
        counts=counts,
        admin_email_configured=admin_email_configured,
        db_uri_configured=db_uri_configured
    )


@admin_bp.route("/settings/cleanup", methods=["POST"])
@admin_required
def cleanup_database():
    """Run safe database cleanup, sync ranks, and verify file paths."""
    action = valid_choice(request.form.get("action", ""), {"sync", "purge_orphans", "seed"}, "")
    try:
        if action == "sync":
            # Recalculate all rankings to ensure consistency
            _engine.rank_candidates(None)
            for j in Job.query.all():
                _engine.rank_candidates(j.id)
            flash("Rankings successfully synchronized.", "success")
        elif action == "purge_orphans":
            # Find and clean up any database Resume records whose physical file is missing
            resumes = Resume.query.all()
            purged = 0
            for r in resumes:
                try:
                    p = get_absolute_path(r.file_path)
                    if not p.is_file():
                        db.session.delete(r)
                        purged += 1
                except Exception:
                    db.session.delete(r)
                    purged += 1
            if purged > 0:
                db.session.commit()
                # Re-calculate
                _engine.rank_candidates(None)
                for j in Job.query.all():
                    _engine.rank_candidates(j.id)
            flash(f"Purged {purged} orphan database records with missing physical files.", "info")
        elif action == "seed":
            # Run seeding script to replenish sample jobs if missing
            from database.seed import seed_sample_jobs
            seed_sample_jobs()
            flash("Sample jobs seeded successfully if table was empty.", "success")
        else:
            flash("Invalid maintenance action request.", "warning")
    except Exception as e:
        db.session.rollback()
        logger.error("Maintenance cleanup failed: %s", e)
        flash(f"Maintenance action failed: {str(e)}", "danger")

    return redirect(url_for("admin.settings"))


# ---------------------------------------------------------------------------
# Manual Candidate Communication Actions (AJAX-triggered)
# ---------------------------------------------------------------------------
@admin_bp.route("/candidates/invite-interview/<int:ranking_id>", methods=["POST"])
@admin_required
def invite_interview(ranking_id: int):
    """Send interview invitation email to the candidate."""
    ranking = db.session.get(CandidateRanking, ranking_id)
    if not ranking:
        return jsonify({"success": False, "message": "Ranking record not found."}), 404

    data = request.get_json() or {}
    date = sanitize_text(data.get("date", ""), max_length=50)
    time = sanitize_text(data.get("time", ""), max_length=50)
    link = sanitize_text(data.get("link", ""), max_length=500)
    notes = sanitize_text(data.get("notes", ""), max_length=2000, allow_newlines=True, collapse_whitespace=False)

    if not date or not time:
        return jsonify({"success": False, "message": "Interview date and time are required."}), 400

    try:
        from email_service.utils import send_candidate_interview_email
        interview_details = {
            "date": date,
            "time": time,
            "link": link,
            "notes": notes
        }
        success = send_candidate_interview_email(ranking, interview_details)
        if success:
            return jsonify({"success": True, "message": f"Interview invitation email dispatched to {ranking.resume.user.email}."})
        else:
            return jsonify({"success": False, "message": "Failed to send email. Check SMTP settings."}), 500
    except Exception as e:
        logger.error("Error sending interview invite for ranking %d: %s", ranking_id, e)
        return jsonify({"success": False, "message": f"An error occurred: {str(e)}"}), 500


@admin_bp.route("/candidates/reject/<int:ranking_id>", methods=["POST"])
@admin_required
def reject_candidate(ranking_id: int):
    """Send rejection notification email and log it."""
    ranking = db.session.get(CandidateRanking, ranking_id)
    if not ranking:
        return jsonify({"success": False, "message": "Ranking record not found."}), 404

    try:
        from email_service.utils import send_candidate_rejection_email
        success = send_candidate_rejection_email(ranking)
        
        # Also remove them from shortlist if they were shortlisted, or update ranking
        if ranking.is_shortlisted:
            ranking.is_shortlisted = False
            db.session.commit()
            
        if success:
            return jsonify({"success": True, "message": f"Rejection email dispatched to {ranking.resume.user.email} and candidate removed from shortlist."})
        else:
            return jsonify({"success": False, "message": "Failed to send email. Check SMTP settings."}), 500
    except Exception as e:
        db.session.rollback()
        logger.error("Error sending rejection for ranking %d: %s", ranking_id, e)
        return jsonify({"success": False, "message": f"An error occurred: {str(e)}"}), 500


@admin_bp.route("/candidates/send-offer/<int:ranking_id>", methods=["POST"])
@admin_required
def send_offer(ranking_id: int):
    """Send job offer email with salary and start date details."""
    ranking = db.session.get(CandidateRanking, ranking_id)
    if not ranking:
        return jsonify({"success": False, "message": "Ranking record not found."}), 404

    data = request.get_json() or {}
    salary = sanitize_text(data.get("salary", ""), max_length=80)
    start_date = sanitize_text(data.get("start_date", ""), max_length=50)
    reply_by = sanitize_text(data.get("reply_by", ""), max_length=50)
    portal_url = sanitize_text(data.get("portal_url", ""), max_length=500)

    if not salary or not start_date:
        return jsonify({"success": False, "message": "Salary and start date are required."}), 400

    if not portal_url:
        try:
            portal_url = url_for("auth.login", _external=True)
        except Exception:
            portal_url = "http://localhost:5000/auth/login"

    try:
        from email_service.utils import send_candidate_offer_email
        offer_details = {
            "salary": salary,
            "start_date": start_date,
            "reply_by": reply_by,
            "portal_url": portal_url
        }
        success = send_candidate_offer_email(ranking, offer_details)
        if success:
            return jsonify({"success": True, "message": f"Job offer email dispatched to {ranking.resume.user.email}."})
        else:
            return jsonify({"success": False, "message": "Failed to send email. Check SMTP settings."}), 500
    except Exception as e:
        logger.error("Error sending job offer for ranking %d: %s", ranking_id, e)
        return jsonify({"success": False, "message": f"An error occurred: {str(e)}"}), 500


# ---------------------------------------------------------------------------
# Report Exporting System
# ---------------------------------------------------------------------------


@admin_bp.route("/export/candidates/excel")
@admin_required
def export_candidates_excel():
    """Export filtered list of candidates to Excel spreadsheet."""
    try:
        from database.models import CandidateProfile, Resume, CandidateScore, CandidateRanking, Skill
        from export_service import generate_candidates_excel
        from flask import send_file
        import io

        # Re-apply the filtering exactly as in candidates()
        query = CandidateProfile.query.join(Resume)

        search = sanitize_text(request.args.get("search", ""), max_length=120)
        if search:
            query = query.filter(
                (CandidateProfile.name.ilike(f"%{escape_like(search)}%", escape="\\")) |
                (CandidateProfile.email.ilike(f"%{escape_like(search)}%", escape="\\")) |
                (CandidateProfile.education.ilike(f"%{escape_like(search)}%", escape="\\"))
            )

        min_exp_raw = sanitize_text(request.args.get("min_experience", ""), max_length=4)
        if min_exp_raw:
            query = query.filter(CandidateProfile.experience >= parse_int(min_exp_raw, minimum=0, maximum=100))

        edu_filter = sanitize_text(request.args.get("edu_filter", ""), max_length=80)
        if edu_filter:
            query = query.filter(CandidateProfile.education.ilike(f"%{escape_like(edu_filter)}%", escape="\\"))

        profiles = query.all()

        min_ats_raw = sanitize_text(request.args.get("min_ats", ""), max_length=4)
        min_ats = parse_int(min_ats_raw, default=0, minimum=0, maximum=100) if min_ats_raw else 0

        # Build serialized data list for generator
        candidates_list = []
        for profile in profiles:
            resume = profile.resume
            score = CandidateScore.query.filter_by(resume_id=resume.id).first()

            if min_ats and (not score or (score.ats_score or 0) < min_ats):
                continue

            ranking = CandidateRanking.query.filter_by(resume_id=resume.id).order_by(
                CandidateRanking.total_score.desc()).first()

            skills = [s.skill_name for s in Skill.query.filter_by(resume_id=resume.id).all()]

            candidates_list.append({
                "id": profile.id,
                "name": profile.name or "Unknown",
                "email": profile.email or "—",
                "phone": profile.phone or "—",
                "experience": profile.experience or 0,
                "education": profile.education or "—",
                "ats_score": score.ats_score if score else 0.0,
                "ml_score": score.ml_score if score else 0.0,
                "hiring_prob": score.hiring_probability if score else 0.0,
                "predicted_role": score.predicted_role if score else "N/A",
                "verdict": score.verdict if score else "Unscored",
                "is_shortlisted": ranking.is_shortlisted if ranking else False,
                "skills": skills
            })

        excel_bytes = generate_candidates_excel(candidates_list)
        
        filename = f"Candidates_Export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        return send_file(
            io.BytesIO(excel_bytes),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        logger.error("Error exporting candidates Excel: %s", e, exc_info=True)
        flash(f"Failed to generate Excel report: {str(e)}", "danger")
        return redirect(url_for("admin.candidates"))


@admin_bp.route("/export/analytics/pdf")
@admin_required
def export_analytics_pdf():
    """Export Platform analytics summary report to PDF."""
    try:
        from database.models import Resume, Job, CandidateRanking, CandidateScore, CandidateProfile
        from export_service import generate_analytics_pdf
        from flask import send_file
        import io

        # 1. Fetch KPIs
        total_resumes = Resume.query.count()
        total_jobs = Job.query.count()
        shortlist_count = CandidateRanking.query.filter_by(is_shortlisted=True).distinct(CandidateRanking.resume_id).count()
        avg_ats_q = db.session.query(func.avg(CandidateScore.ats_score)).scalar()
        avg_ats = round(avg_ats_q, 1) if avg_ats_q else 0.0
        avg_total_q = db.session.query(func.avg(CandidateRanking.total_score)).scalar()
        avg_total = round(avg_total_q, 1) if avg_total_q else 0.0

        kpi_data = {
            "total_resumes": total_resumes,
            "total_jobs": total_jobs,
            "shortlisted": shortlist_count,
            "avg_ats": avg_ats,
            "avg_total": avg_total
        }

        # 2. Fetch Experience distribution
        profiles = CandidateProfile.query.all()
        exp_bins = {"0-1 Yrs": 0, "2-3 Yrs": 0, "4-5 Yrs": 0, "6-9 Yrs": 0, "10+ Yrs": 0}
        for p in profiles:
            yrs = p.experience or 0
            if yrs <= 1:
                exp_bins["0-1 Yrs"] += 1
            elif yrs <= 3:
                exp_bins["2-3 Yrs"] += 1
            elif yrs <= 5:
                exp_bins["4-5 Yrs"] += 1
            elif yrs <= 9:
                exp_bins["6-9 Yrs"] += 1
            else:
                exp_bins["10+ Yrs"] += 1
        
        experience_data = {
            "labels": list(exp_bins.keys()),
            "values": list(exp_bins.values())
        }

        # 3. Verdicts breakdown
        verdict_q = (
            db.session.query(CandidateScore.verdict, func.count(CandidateScore.id))
            .group_by(CandidateScore.verdict)
            .all()
        )
        verdict_labels = [v[0] if v[0] else "Unknown" for v in verdict_q]
        verdict_values = [v[1] for v in verdict_q]
        verdicts_data = {
            "labels": verdict_labels,
            "values": verdict_values
        }

        # 4. Jobs List stats
        jobs = Job.query.order_by(Job.title.asc()).all()
        jobs_list_stats = []
        for job in jobs:
            applicants = CandidateRanking.query.filter_by(job_id=job.id).count()
            shortlisted = CandidateRanking.query.filter_by(job_id=job.id, is_shortlisted=True).count()
            jobs_list_stats.append({
                "job": job,
                "applicants": applicants,
                "shortlisted": shortlisted
            })

        pdf_bytes = generate_analytics_pdf(
            kpi=kpi_data,
            experience=experience_data,
            shortlist=None,
            verdicts=verdicts_data,
            resume_status=None,
            score_dist=None,
            jobs_list=jobs_list_stats
        )

        filename = f"IntelliHire_Analytics_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        logger.error("Error exporting analytics PDF: %s", e, exc_info=True)
        flash(f"Failed to generate PDF summary: {str(e)}", "danger")
        return redirect(url_for("admin.analytics"))


@admin_bp.route("/export/analytics/excel")
@admin_required
def export_analytics_excel():
    """Export Platform analytics to multi-sheet Excel spreadsheet."""
    try:
        from database.models import Resume, Job, CandidateRanking, CandidateScore, CandidateProfile, EmailLog
        from export_service import generate_analytics_excel
        from flask import send_file
        import io

        # 1. Fetch KPIs
        total_resumes = Resume.query.count()
        total_jobs = Job.query.count()
        shortlist_count = CandidateRanking.query.filter_by(is_shortlisted=True).distinct(CandidateRanking.resume_id).count()
        avg_ats_q = db.session.query(func.avg(CandidateScore.ats_score)).scalar()
        avg_ats = round(avg_ats_q, 1) if avg_ats_q else 0.0
        avg_total_q = db.session.query(func.avg(CandidateRanking.total_score)).scalar()
        avg_total = round(avg_total_q, 1) if avg_total_q else 0.0

        kpi_data = {
            "total_resumes": total_resumes,
            "total_jobs": total_jobs,
            "shortlisted": shortlist_count,
            "avg_ats": avg_ats,
            "avg_total": avg_total
        }

        # 2. Experience distribution
        profiles = CandidateProfile.query.all()
        exp_bins = {"0-1 Yrs": 0, "2-3 Yrs": 0, "4-5 Yrs": 0, "6-9 Yrs": 0, "10+ Yrs": 0}
        for p in profiles:
            yrs = p.experience or 0
            if yrs <= 1:
                exp_bins["0-1 Yrs"] += 1
            elif yrs <= 3:
                exp_bins["2-3 Yrs"] += 1
            elif yrs <= 5:
                exp_bins["4-5 Yrs"] += 1
            elif yrs <= 9:
                exp_bins["6-9 Yrs"] += 1
            else:
                exp_bins["10+ Yrs"] += 1
        
        experience_data = {
            "labels": list(exp_bins.keys()),
            "values": list(exp_bins.values())
        }

        # 3. Verdicts breakdown
        verdict_q = (
            db.session.query(CandidateScore.verdict, func.count(CandidateScore.id))
            .group_by(CandidateScore.verdict)
            .all()
        )
        verdict_labels = [v[0] if v[0] else "Unknown" for v in verdict_q]
        verdict_values = [v[1] for v in verdict_q]
        verdicts_data = {
            "labels": verdict_labels,
            "values": verdict_values
        }

        # 4. Jobs List stats
        jobs = Job.query.order_by(Job.title.asc()).all()
        jobs_list_stats = []
        for job in jobs:
            applicants = CandidateRanking.query.filter_by(job_id=job.id).count()
            shortlisted = CandidateRanking.query.filter_by(job_id=job.id, is_shortlisted=True).count()
            jobs_list_stats.append({
                "job": job,
                "applicants": applicants,
                "shortlisted": shortlisted
            })

        # 5. Fetch Email logs audit trail (limit to 200 for file size sanity)
        email_logs = EmailLog.query.order_by(EmailLog.sent_at.desc()).limit(200).all()

        excel_bytes = generate_analytics_excel(
            kpi=kpi_data,
            experience=experience_data,
            verdicts=verdicts_data,
            jobs_list=jobs_list_stats,
            email_logs_data=email_logs
        )

        filename = f"IntelliHire_Analytics_Export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        return send_file(
            io.BytesIO(excel_bytes),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        logger.error("Error exporting analytics Excel: %s", e, exc_info=True)
        flash(f"Failed to generate Excel analytics: {str(e)}", "danger")
        return redirect(url_for("admin.analytics"))
