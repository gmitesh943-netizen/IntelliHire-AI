"""
Route controllers for the AI Interview Question Generator module.
"""
import json
import logging
from flask import render_template, redirect, url_for, flash, request, g, abort
from auth.decorators import login_required, admin_required
from database.db import db
from database.models import Resume, InterviewSession, ROLE_ADMIN, ROLE_CANDIDATE
from interview import interview_bp
from interview.service import InterviewGeneratorService

logger = logging.getLogger(__name__)

def _get_user_resume(resume_id: int) -> Resume | None:
    """Helper to load resume and check ownership, allowing admins access to all."""
    if g.current_user.role == ROLE_ADMIN:
        return Resume.query.get(resume_id)
    return Resume.query.filter_by(id=resume_id, user_id=g.current_user.id).first()

@interview_bp.route("/generate/<int:resume_id>", methods=["GET", "POST"])
@login_required
def generate(resume_id: int):
    """Generate interview questions for a resume."""
    resume = _get_user_resume(resume_id)
    if not resume:
        flash("Resume not found or access denied.", "danger")
        return redirect(url_for("uploads.my_resumes"))

    if not resume.parsed_text:
        flash("Resume text content is empty. Parse the resume first.", "warning")
        return redirect(url_for("parser.resume_preview", resume_id=resume.id))

    # Pull predicted role as default option
    score = resume.scores.first()
    predicted_role = score.predicted_role if score else "Full Stack Developer"

    if request.method == "POST":
        role = request.form.get("role", "").strip() or "Software Engineer"
        difficulty = request.form.get("difficulty", "Intermediate").strip()

        if difficulty not in ["Beginner", "Intermediate", "Advanced"]:
            difficulty = "Intermediate"

        try:
            service = InterviewGeneratorService()
            questions_dict = service.generate_interview(resume.parsed_text, role, difficulty)

            # Store in database
            session = InterviewSession(
                resume_id=resume.id,
                job_role=role,
                difficulty=difficulty,
                questions_data=json.dumps(questions_dict)
            )
            db.session.add(session)
            db.session.commit()

            flash("AI Interview questions generated successfully!", "success")
            return redirect(url_for("interview.session_detail", session_id=session.id))

        except Exception as e:
            db.session.rollback()
            logger.exception("Failed to generate or save interview questions")
            flash(f"Failed to generate questions: {str(e)}", "danger")

    return render_template(
        "interview/generate.html",
        page_title="AI Interview Generator",
        resume=resume,
        default_role=predicted_role
    )

@interview_bp.route("/session/<int:session_id>")
@login_required
def session_detail(session_id: int):
    """View generated interview questions and answers."""
    session = InterviewSession.query.get(session_id)
    if not session:
        flash("Interview session not found.", "danger")
        return redirect(url_for("interview.history"))

    # Authorize: candidate must own resume, admin can view all
    resume = _get_user_resume(session.resume_id)
    if not resume:
        flash("Access denied.", "danger")
        return redirect(url_for("interview.history"))

    questions = session.get_questions()

    return render_template(
        "interview/session.html",
        page_title=f"AI Interview: {session.job_role}",
        session=session,
        questions=questions
    )

@interview_bp.route("/history")
@login_required
def history():
    """List historical interview question sets."""
    # Filter based on user role
    if g.current_user.role == ROLE_ADMIN:
        sessions = InterviewSession.query.order_by(InterviewSession.created_at.desc()).all()
    else:
        sessions = (
            InterviewSession.query.join(Resume)
            .filter(Resume.user_id == g.current_user.id)
            .order_by(InterviewSession.created_at.desc())
            .all()
        )

    return render_template(
        "interview/history.html",
        page_title="Interview Prep History",
        sessions=sessions
    )

@interview_bp.route("/delete/<int:session_id>", methods=["POST"])
@login_required
def delete(session_id: int):
    """Delete an interview session."""
    session = InterviewSession.query.get(session_id)
    if not session:
        flash("Interview session not found.", "danger")
        return redirect(url_for("interview.history"))

    # Authorize
    resume = _get_user_resume(session.resume_id)
    if not resume:
        flash("Access denied.", "danger")
        return redirect(url_for("interview.history"))

    try:
        db.session.delete(session)
        db.session.commit()
        flash("Interview questions removed successfully.", "info")
    except Exception as e:
        db.session.rollback()
        logger.error("Failed to delete interview session: %s", e)
        flash("Failed to delete interview session.", "danger")

    return redirect(url_for("interview.history"))
