"""
Resume Analyzer Orchestrator for IntelliHire AI.
Coordinates reading parsed resume text, running the OpenAI API analysis,
invoking the hybrid ATS calculator, and committing the results to the database.
"""
import json
import logging
from database.db import db
from database.models import Resume, AIAnalysis
from ai_analysis.openai_service import OpenAIService
from ai_analysis.ats_calculator import ATSCalculator
from markupsafe import escape

logger = logging.getLogger(__name__)

class ResumeAnalyzer:
    """Orchestrator class to run OpenAI resume analysis and persist results."""

    @staticmethod
    def analyze_and_store(resume_id: int) -> tuple[bool, str]:
        """
        Runs the full AI resume analysis pipeline.
        
        Workflow:
            1. Fetch resume and parsed text.
            2. Call OpenAI API wrapper.
            3. Apply ATS heuristics.
            4. Persist structured metrics inside database.
            
        Returns:
            (success: bool, message: str)
        """
        # 1. Fetch Resume
        resume = Resume.query.get(resume_id)
        if not resume:
            return False, "Resume record not found."

        if not resume.parsed_text:
            return False, "Resume has no parsed text content. Parse the resume first."

        # 2. Call OpenAI Service
        service = OpenAIService()
        result = service.analyze_resume_text(resume.parsed_text)
        if not result["success"]:
            return False, result["message"]

        ai_data = result["data"]

        try:
            # 3. Gather Profile context for ATS Calculation
            profile_dict = {}
            if resume.profile:
                profile_dict = {
                    "email": resume.profile.email,
                    "phone": resume.profile.phone,
                    "linkedin": resume.profile.linkedin,
                    "github": resume.profile.github
                }

            # Calculate hybrid ATS score
            ai_predicted_score = ai_data.get("ai_ats_score", 70)
            final_ats_score = ATSCalculator.calculate_ats_score(
                resume.parsed_text,
                profile_dict,
                ai_predicted_score
            )

            # 4. Save to Database
            analysis = AIAnalysis.query.filter_by(resume_id=resume_id).first()
            if not analysis:
                analysis = AIAnalysis(resume_id=resume_id)
                db.session.add(analysis)

            analysis.resume_summary = ai_data.get("resume_summary")
            analysis.ats_score = final_ats_score
            
            # Serialize lists/arrays to JSON strings for robust storage
            analysis.strengths = json.dumps(ai_data.get("strengths", []))
            analysis.weaknesses = json.dumps(ai_data.get("weaknesses", []))
            analysis.missing_skills = json.dumps(ai_data.get("missing_skills", []))
            analysis.improvement_suggestions = json.dumps(ai_data.get("improvement_suggestions", []))
            analysis.career_suggestions = json.dumps(ai_data.get("career_suggestions", []))
            analysis.hiring_insights = ai_data.get("hiring_insights")

            db.session.commit()

            # Trigger admin notification
            try:
                from email_service.utils import send_admin_alert_email
                from flask import url_for
                send_admin_alert_email(
                    event_name="AI Resume Analysis Complete",
                    event_details=(
                        f"AI analysis has completed for resume #{resume.id}.<br>"
                        f"<strong>Candidate:</strong> {escape(resume.user.full_name)}<br>"
                        f"<strong>ATS Score:</strong> {analysis.ats_score}/100<br>"
                        f"<strong>Summary:</strong> {escape((analysis.resume_summary or '')[:200])}..."
                    ),
                    action_url=url_for("admin.view_parsed_resume", resume_id=resume.id, _external=True)
                )
            except Exception as email_err:
                logger.error("Failed to trigger AI analysis complete admin alert: %s", email_err)
            
            logger.info("Successfully saved AI analysis results for resume_id=%d", resume_id)
            return True, "AI analysis and ATS scoring completed successfully."

        except Exception as exc:
            db.session.rollback()
            logger.exception("Failed to store AI analysis for resume_id=%d", resume_id)
            return False, f"Database error while saving analysis: {exc}"
