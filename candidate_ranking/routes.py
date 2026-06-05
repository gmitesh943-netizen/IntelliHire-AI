import logging
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from auth.decorators import admin_required
from database.db import db
from database.models import CandidateRanking, RankHistory, Job, Resume, CandidateProfile
from .engine import RankingEngine
from security import parse_float, parse_int, sanitize_text, valid_choice

logger = logging.getLogger(__name__)

candidate_ranking_bp = Blueprint("candidate_ranking", __name__)
_engine = RankingEngine()

@candidate_ranking_bp.route("/candidate-ranking", methods=["GET"])
@admin_required
def ranking_dashboard():
    """HR Leaderboard and Candidate Ranking Dashboard.

    Displays candidates ranked by suitability. Allows job matching selection,
    filtering, and sorting parameters.
    """
    # Fetch all jobs for dropdown
    jobs = Job.query.order_by(Job.title.asc()).all()

    # Get active job filter
    job_id_raw = sanitize_text(request.args.get("job_id"), max_length=20)
    job_id = None
    if job_id_raw and job_id_raw != "global":
        parsed_job_id = parse_int(job_id_raw, default=0, minimum=0)
        job_id = parsed_job_id if parsed_job_id > 0 else None

    # Trigger ranking calculation to refresh scores in database
    try:
        _engine.rank_candidates(job_id)
    except Exception as e:
        logger.error("Ranking calculation failed: %s", e)
        flash("Could not calculate candidate rankings: " + str(e), "danger")

    # Base query for rankings
    query = CandidateRanking.query.filter_by(job_id=job_id)

    # 1. Filters
    # Min Experience
    min_exp_raw = sanitize_text(request.args.get("min_experience"), max_length=4)
    min_exp = None
    if min_exp_raw:
        try:
            min_exp = parse_int(min_exp_raw, default=0, minimum=0, maximum=100)
            # Join Resume -> CandidateProfile to filter on experience
            query = query.join(Resume).join(CandidateProfile).filter(CandidateProfile.experience >= min_exp)
        except ValueError:
            pass

    # Min Overall Score
    min_score_raw = sanitize_text(request.args.get("min_score"), max_length=4)
    min_score = None
    if min_score_raw:
        try:
            min_score = parse_float(min_score_raw, default=0.0, minimum=0.0, maximum=100.0)
            query = query.filter(CandidateRanking.total_score >= min_score)
        except ValueError:
            pass

    # Shortlist status filter
    status = valid_choice(request.args.get("status", "all"), {"all", "shortlisted"}, "all")
    if status == "shortlisted":
        query = query.filter(CandidateRanking.is_shortlisted == True)

    # 2. Sorting
    sort_by = valid_choice(request.args.get("sort_by", "total_score"), {"total_score", "ats_score", "ml_score", "skills_match", "experience", "rank"}, "total_score")
    order = valid_choice(request.args.get("order", "desc"), {"asc", "desc"}, "desc")

    sort_map = {
        "total_score": CandidateRanking.total_score,
        "ats_score": CandidateRanking.ats_score,
        "ml_score": CandidateRanking.ml_score,
        "skills_match": CandidateRanking.skills_match,
        "experience": CandidateRanking.experience_score,
        "rank": CandidateRanking.rank
    }
    
    sort_field = sort_map.get(sort_by, CandidateRanking.total_score)
    if order == "asc":
        query = query.order_by(sort_field.asc())
    else:
        query = query.order_by(sort_field.desc())

    rankings = query.all()

    # Get active job if filtered
    active_job = db.session.get(Job, job_id) if job_id else None

    return render_template(
        "ranking_dashboard.html",
        page_title="Candidate Leaderboard",
        rankings=rankings,
        jobs=jobs,
        active_job=active_job,
        selected_job_id=job_id_raw or "global",
        filters={
            "min_experience": min_exp,
            "min_score": min_score,
            "status": status,
            "sort_by": sort_by,
            "order": order
        }
    )

@candidate_ranking_bp.route("/shortlisted-candidates", methods=["GET"])
@admin_required
def shortlisted_candidates():
    """Shortlisted candidates review page."""
    # Base query for all shortlisted candidates
    query = CandidateRanking.query.filter_by(is_shortlisted=True)
    
    # Filter by job if supplied
    job_id_raw = sanitize_text(request.args.get("job_id"), max_length=20)
    job_id = None
    if job_id_raw and job_id_raw != "global":
        try:
            parsed_job_id = parse_int(job_id_raw, default=0, minimum=0)
            if parsed_job_id > 0:
                job_id = parsed_job_id
                query = query.filter_by(job_id=job_id)
        except ValueError:
            pass
            
    rankings = query.order_by(CandidateRanking.total_score.desc()).all()
    jobs = Job.query.order_by(Job.title.asc()).all()
    active_job = db.session.get(Job, job_id) if job_id else None

    # Calculate some summary stats for the dashboard
    total_shortlisted = len(rankings)
    avg_score = 0.0
    if total_shortlisted > 0:
        avg_score = sum(r.total_score for r in rankings) / total_shortlisted
        avg_score = round(avg_score, 1)

    return render_template(
        "shortlist.html",
        page_title="Shortlisted Leaders",
        rankings=rankings,
        jobs=jobs,
        active_job=active_job,
        selected_job_id=job_id_raw or "global",
        total_shortlisted=total_shortlisted,
        avg_score=avg_score
    )

@candidate_ranking_bp.route("/candidate-ranking/toggle-shortlist/<int:ranking_id>", methods=["POST"])
@admin_required
def toggle_shortlist(ranking_id: int):
    """Toggle the shortlist status of a candidate ranking."""
    ranking = db.session.get(CandidateRanking, ranking_id)
    if not ranking:
        return jsonify({"success": False, "message": "Ranking record not found."}), 404

    # Toggle boolean
    ranking.is_shortlisted = not ranking.is_shortlisted
    try:
        db.session.commit()
        logger.info("Toggled shortlist status for ranking %d to %s", ranking_id, ranking.is_shortlisted)
        
        # Trigger email if shortlisted
        if ranking.is_shortlisted:
            try:
                from email_service.utils import send_candidate_shortlist_email
                send_candidate_shortlist_email(ranking)
            except Exception as email_err:
                logger.error("Failed to send candidate shortlist email: %s", email_err)
                
        return jsonify({
            "success": True, 
            "is_shortlisted": ranking.is_shortlisted,
            "message": "Candidate shortlisting status updated successfully."
        })
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to toggle shortlist for ranking %d: %s", ranking_id, e)
        return jsonify({"success": False, "message": "Database write failed: " + str(e)}), 500
