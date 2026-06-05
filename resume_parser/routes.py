"""
Resume parsing routes — manual re-parse and preview pages.
"""
import logging

from flask import Blueprint, flash, g, redirect, render_template, url_for

from auth.decorators import login_required
from database.models import Resume
from resume_parser.parser import STATUS_COMPLETED, STATUS_FAILED, STATUS_PENDING, STATUS_PROCESSING
from resume_parser.service import get_parsed_summary, parse_and_store
from resume_parser.skill_extractor import (
    extract_and_save_skills,
    STATUS_PENDING as SKILL_PENDING,
    STATUS_PROCESSING as SKILL_PROCESSING,
    STATUS_COMPLETED as SKILL_COMPLETED,
    STATUS_FAILED as SKILL_FAILED,
)
import json
from resume_parser.info_extractor import extract_and_save_profile
from ai_analysis.resume_analyzer import ResumeAnalyzer

logger = logging.getLogger(__name__)

parser_bp = Blueprint("parser", __name__)


def _get_user_resume(resume_id: int) -> Resume | None:
    return Resume.query.filter_by(id=resume_id, user_id=g.current_user.id).first()


@parser_bp.route("/parse-resume/<int:resume_id>", methods=["GET", "POST"])
@login_required
def parse_resume(resume_id: int):
    """Manually trigger (or re-trigger) resume parsing."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    success, message = parse_and_store(resume_id, g.current_user.id)

    if success:
        flash(message, "success")
    else:
        flash(message, "danger")

    return redirect(url_for("parser.resume_preview", resume_id=resume_id))


@parser_bp.route("/resume-preview/<int:resume_id>")
@login_required
def resume_preview(resume_id: int):
    """Display parsed resume text and structured field preview."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    summary = get_parsed_summary(resume)
    status_labels = {
        STATUS_PENDING: ("Pending", "secondary"),
        STATUS_PROCESSING: ("Processing", "warning"),
        STATUS_COMPLETED: ("Completed", "success"),
        STATUS_FAILED: ("Failed", "danger"),
    }
    status_label, status_class = status_labels.get(
        resume.parsing_status or STATUS_PENDING,
        ("Unknown", "secondary"),
    )

    skill_status_labels = {
        SKILL_PENDING: ("Pending", "secondary"),
        SKILL_PROCESSING: ("Processing", "warning"),
        SKILL_COMPLETED: ("Completed", "success"),
        SKILL_FAILED: ("Failed", "danger"),
    }
    skill_status_label, skill_status_class = skill_status_labels.get(
        resume.skill_extraction_status or SKILL_PENDING,
        ("Pending", "secondary"),
    )

    return render_template(
        "resume_preview.html",
        page_title="Resume Preview",
        resume=resume,
        summary=summary,
        status_label=status_label,
        status_class=status_class,
        skill_status_label=skill_status_label,
        skill_status_class=skill_status_class,
    )


@parser_bp.route("/extract-skills/<int:resume_id>", methods=["GET", "POST"])
@login_required
def extract_skills(resume_id: int):
    """Trigger technical skill extraction using spaCy NLP."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    # Force re-parse if parsed text is completely empty
    if not resume.parsed_text:
        success, msg = parse_and_store(resume_id, g.current_user.id)
        if not success:
            flash(f"Could not parse resume file: {msg}", "danger")
            return redirect(url_for("parser.resume_preview", resume_id=resume_id))

    success, message = extract_and_save_skills(resume_id)

    if success:
        flash(message, "success")
        return redirect(url_for("parser.skills_preview", resume_id=resume_id))
    else:
        flash(message, "danger")
        return redirect(url_for("parser.resume_preview", resume_id=resume_id))


@parser_bp.route("/skills/<int:resume_id>")
@login_required
def skills_preview(resume_id: int):
    """Display extracted skills with beautiful cards, badges, and progress circles."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    skills = resume.skills.all()
    
    # Calculate proficiency tiers for UI display
    skills_with_tiers = []
    for skill in skills:
        score = skill.confidence_score or 0.0
        percentage = int(score * 100)
        
        # Decide tier based on confidence
        if score >= 0.80:
            tier = "Expert"
            badge_class = "success"
        elif score >= 0.65:
            tier = "Advanced"
            badge_class = "info"
        elif score >= 0.50:
            tier = "Intermediate"
            badge_class = "warning"
        else:
            tier = "Beginner"
            badge_class = "secondary"
            
        skills_with_tiers.append({
            "name": skill.skill_name,
            "score": score,
            "percentage": percentage,
            "tier": tier,
            "badge_class": badge_class
        })

    # Sort skills by confidence score descending
    skills_with_tiers.sort(key=lambda x: x["score"], reverse=True)

    status_labels = {
        SKILL_PENDING: ("Pending", "secondary"),
        SKILL_PROCESSING: ("Processing", "warning"),
        SKILL_COMPLETED: ("Completed", "success"),
        SKILL_FAILED: ("Failed", "danger"),
    }
    status_label, status_class = status_labels.get(
        resume.skill_extraction_status or SKILL_PENDING,
        ("Pending", "secondary"),
    )

    return render_template(
        "skills_preview.html",
        page_title="Skills Preview",
        resume=resume,
        skills=skills_with_tiers,
        status_label=status_label,
        status_class=status_class
    )


@parser_bp.route("/extract-info/<int:resume_id>", methods=["GET", "POST"])
@login_required
def extract_info(resume_id: int):
    """Trigger candidate details extraction using Regex and spaCy NER."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    # Force re-parse if parsed text is empty
    if not resume.parsed_text:
        success, msg = parse_and_store(resume_id, g.current_user.id)
        if not success:
            flash(f"Could not parse resume file: {msg}", "danger")
            return redirect(url_for("parser.resume_preview", resume_id=resume_id))

    success, message = extract_and_save_profile(resume_id)

    if success:
        flash(message, "success")
        return redirect(url_for("parser.candidate_profile", resume_id=resume_id))
    else:
        flash(message, "danger")
        return redirect(url_for("parser.resume_preview", resume_id=resume_id))


@parser_bp.route("/candidate-profile/<int:resume_id>")
@login_required
def candidate_profile(resume_id: int):
    """Display extracted candidate details, contact grid, timeline, and score values."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    profile = resume.profile
    if not profile:
        flash("No candidate profile details extracted yet.", "warning")
        return redirect(url_for("parser.resume_preview", resume_id=resume_id))

    # Parse certifications back into a list for presentation
    certs_list = [c.strip() for c in profile.certifications.split(",")] if profile.certifications else []

    # Calculate an overall profile completeness percentage
    fields = [profile.name, profile.email, profile.phone, profile.education, profile.experience, profile.certifications, profile.linkedin, profile.github]
    filled_fields = sum(1 for f in fields if f)
    completeness = int((filled_fields / len(fields)) * 100)

    return render_template(
        "candidate_profile.html",
        page_title="Candidate Profile",
        resume=resume,
        profile=profile,
        certs=certs_list,
        completeness=completeness
    )


@parser_bp.route("/analyze-resume/<int:resume_id>", methods=["GET", "POST"])
@login_required
def analyze_resume(resume_id: int):
    """Trigger OpenAI API resume analysis and hybrid ATS scoring."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    # Force re-parse if parsed text is empty
    if not resume.parsed_text:
        success, msg = parse_and_store(resume_id, g.current_user.id)
        if not success:
            flash(f"Could not parse resume file: {msg}", "danger")
            return redirect(url_for("parser.resume_preview", resume_id=resume_id))

    # Run OpenAI Analysis
    success, message = ResumeAnalyzer.analyze_and_store(resume_id)

    if success:
        flash(message, "success")
        return redirect(url_for("parser.ai_analysis", resume_id=resume_id))
    else:
        flash(message, "danger")
        return redirect(url_for("parser.resume_preview", resume_id=resume_id))


@parser_bp.route("/ai-analysis/<int:resume_id>")
@login_required
def ai_analysis(resume_id: int):
    """Display modern AI Analysis and ATS Dashboard for a resume."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    analysis = resume.ai_analysis
    if not analysis:
        flash("No AI analysis results available. Trigger AI Analysis first.", "warning")
        return redirect(url_for("parser.resume_preview", resume_id=resume_id))

    # Helper helper to safely deserialize JSON fields from DB
    def safe_json_load(json_str: str | None) -> list:
        if not json_str:
            return []
        try:
            data = json.loads(json_str)
            if isinstance(data, list):
                return data
            return [data]
        except (json.JSONDecodeError, TypeError):
            return []

    strengths = safe_json_load(analysis.strengths)
    weaknesses = safe_json_load(analysis.weaknesses)
    missing_skills = safe_json_load(analysis.missing_skills)
    improvement_suggestions = safe_json_load(analysis.improvement_suggestions)
    career_suggestions = safe_json_load(analysis.career_suggestions)

    # ATS score category for color classes
    score = analysis.ats_score or 0
    if score >= 80:
        score_class = "success"
        score_desc = "Excellent match for industry ATS standards."
    elif score >= 55:
        score_class = "warning"
        score_desc = "Good structure, but has clear areas for improvement."
    else:
        score_class = "danger"
        score_desc = "Critical formatting or content issues detected."

    return render_template(
        "ai_analysis.html",
        page_title="AI Resume Analysis",
        resume=resume,
        analysis=analysis,
        strengths=strengths,
        weaknesses=weaknesses,
        missing_skills=missing_skills,
        improvement_suggestions=improvement_suggestions,
        career_suggestions=career_suggestions,
        score_class=score_class,
        score_desc=score_desc
    )


@parser_bp.route("/predict-score/<int:resume_id>", methods=["GET", "POST"])
@login_required
def predict_score(resume_id: int):
    """Run ML prediction and store scores in SQLite/MySQL database."""
    from database.db import db
    from database.models import CandidateScore

    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    try:
        from ml_model import get_predictor
        predictor = get_predictor()
        res = predictor.predict(resume_id)

        # Get or create candidate score
        
        score = CandidateScore.query.filter_by(resume_id=resume_id).first()
        if not score:
            score = CandidateScore(resume_id=resume_id)
            db.session.add(score)

        # Save ATS score from AI analysis if available
        ats = 0.0
        if resume.ai_analysis:
            ats = float(resume.ai_analysis.ats_score or 0.0)

        score.ats_score = ats
        score.ml_score = res["ml_score"]
        score.hiring_probability = res["hiring_probability"]
        score.prediction_confidence = res["confidence_score"]
        score.verdict = res["verdict"]
        score.predicted_role = res.get("predicted_role")
        score.role_confidence = res.get("role_confidence", 0.0)

        db.session.commit()
        flash("ML Hiring Prediction generated successfully!", "success")
        return redirect(url_for("parser.candidate_score", resume_id=resume_id))

    except Exception as exc:
        db.session.rollback()
        logger.error("ML Prediction failed: %s", exc)
        flash(f"ML Prediction failed: {str(exc)}", "danger")
        return redirect(url_for("parser.resume_preview", resume_id=resume_id))


@parser_bp.route("/candidate-score/<int:resume_id>")
@login_required
def candidate_score(resume_id: int):
    """Render the candidate ML score and hiring prediction dashboard."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    from database.models import CandidateScore
    score = CandidateScore.query.filter_by(resume_id=resume_id).first()
    if not score:
        flash("No ML prediction available. Please run prediction first.", "warning")
        return redirect(url_for("parser.resume_preview", resume_id=resume_id))

    # Re-run predictor logic to get the per-feature breakdown for display
    try:
        from ml_model import get_predictor
        predictor = get_predictor()
        res = predictor.predict(resume_id)
    except Exception as exc:
        logger.error("Error generating live breakdown: %s", exc)
        # Safe fallback if model loading or prediction fails
        res = {
            "ml_score": score.ml_score,
            "hiring_probability": score.hiring_probability,
            "confidence_score": score.prediction_confidence,
            "confidence_label": "Medium" if score.prediction_confidence >= 20 else "Low",
            "confidence_class": "warning" if score.prediction_confidence >= 20 else "danger",
            "verdict": score.verdict or "Reject",
            "verdict_class": "success" if (score.verdict == "Strong Hire") else ("warning" if score.verdict == "Possible Hire" else "danger"),
            "feature_breakdown": {
                "Skills Detected": 0.0,
                "Experience (yrs)": 0.0,
                "Education Level": 0.0,
                "ATS Score": score.ats_score,
                "Certifications": "No",
                "LinkedIn": "No",
                "GitHub": "No",
                "Avg Skill Confidence": "0.0%"
            }
        }
        if score.prediction_confidence >= 40:
            res["confidence_label"] = "High"
            res["confidence_class"] = "success"

    return render_template(
        "candidate_score.html",
        page_title="Candidate Scoring & Prediction",
        resume=resume,
        score=score,
        prediction=res
    )


@parser_bp.route("/export/candidate/pdf/<int:resume_id>")
@login_required
def export_candidate_pdf(resume_id: int):
    """Export single candidate dossier PDF report with authorization checks."""
    try:
        from database.models import Resume, CandidateProfile, CandidateScore, AIAnalysis, SkillGapAnalysis, ROLE_ADMIN
        from export_service import generate_candidate_pdf
        from database.db import db
        from flask import send_file, flash, redirect, url_for, g
        import io
        from datetime import datetime

        resume = db.session.get(Resume, resume_id)
        if not resume:
            flash("Resume not found.", "danger")
            return redirect(url_for("uploads.my_resumes"))

        # Authorization check: only admin or the resume owner can export
        if g.current_user.role != ROLE_ADMIN and resume.user_id != g.current_user.id:
            flash("Access denied. You are not authorized to export this report.", "danger")
            return redirect(url_for("uploads.my_resumes"))

        profile = resume.profile
        if not profile:
            flash("Candidate profile details not extracted yet. Run extraction first.", "warning")
            return redirect(url_for("parser.resume_preview", resume_id=resume_id))

        score = CandidateScore.query.filter_by(resume_id=resume.id).first()
        ai_analysis = resume.ai_analysis
        
        # Get optional skill gap analysis
        skill_gaps = SkillGapAnalysis.query.filter_by(resume_id=resume.id).first()

        pdf_bytes = generate_candidate_pdf(profile, resume, score, ai_analysis, skill_gaps)
        
        # Clean filename
        safe_name = "".join(x for x in (profile.name or "candidate") if x.isalnum() or x in " -_").strip()
        filename = f"Candidate_Dossier_{safe_name}_{resume_id}.pdf"
        
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error("Error exporting candidate PDF: %s", e, exc_info=True)
        flash(f"Failed to generate candidate report: {str(e)}", "danger")
        return redirect(url_for("parser.candidate_profile", resume_id=resume_id))



