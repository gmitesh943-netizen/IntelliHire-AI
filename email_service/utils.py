import os
from flask import current_app, render_template, url_for
from email_service import send_email

def _get_candidate_info(ranking):
    """Helper to extract candidate name, email, and job title from a CandidateRanking."""
    resume = ranking.resume
    user = resume.user
    
    # Try to get candidate name/email from profile extraction first
    profile = getattr(resume, 'profile', None)
    candidate_name = (profile.name if profile and profile.name else user.full_name) or "Candidate"
    candidate_email = (profile.email if profile and profile.email else user.email) or user.email
    
    job_title = ranking.job.title if ranking.job else "General Role"
    return candidate_name, candidate_email, job_title


def send_candidate_shortlist_email(ranking):
    """Sends a congratulatory email when a candidate is shortlisted."""
    candidate_name, candidate_email, job_title = _get_candidate_info(ranking)
    
    if not candidate_email:
        return False
        
    subject = f"Congratulations! You've been shortlisted for {job_title}"
    
    # Build dashboard URL (fallback if request context doesn't permit url_for)
    try:
        dashboard_url = url_for("index", _external=True) + "auth/login"
    except Exception:
        dashboard_url = "http://localhost:5000/auth/login"
        
    html_body = render_template(
        "email/shortlist.html",
        candidate_name=candidate_name,
        job_title=job_title,
        dashboard_url=dashboard_url
    )
    
    return send_email(
        subject=subject,
        recipients=candidate_email,
        html_body=html_body,
        email_type="shortlist",
        resume_id=ranking.resume_id,
        user_id=ranking.resume.user_id
    )


def send_candidate_interview_email(ranking, interview_details):
    """
    Sends an interview invite.
    interview_details is a dict containing:
      - 'date': e.g. 'June 10, 2026'
      - 'time': e.g. '10:00 AM UTC'
      - 'link': e.g. 'https://zoom.us/j/...' (optional)
      - 'notes': e.g. 'Please bring a copy of your resume.' (optional)
    """
    candidate_name, candidate_email, job_title = _get_candidate_info(ranking)
    
    if not candidate_email:
        return False
        
    subject = f"Interview Invitation: {job_title} Role"
    
    html_body = render_template(
        "email/interview.html",
        candidate_name=candidate_name,
        job_title=job_title,
        interview_date=interview_details.get("date", "To Be Scheduled"),
        interview_time=interview_details.get("time", ""),
        meeting_link=interview_details.get("link", ""),
        additional_info=interview_details.get("notes", "")
    )
    
    return send_email(
        subject=subject,
        recipients=candidate_email,
        html_body=html_body,
        email_type="interview",
        resume_id=ranking.resume_id,
        user_id=ranking.resume.user_id
    )


def send_candidate_rejection_email(ranking):
    """Sends a rejection email to a candidate."""
    candidate_name, candidate_email, job_title = _get_candidate_info(ranking)
    
    if not candidate_email:
        return False
        
    subject = f"Application Update: {job_title}"
    
    html_body = render_template(
        "email/rejection.html",
        candidate_name=candidate_name,
        job_title=job_title
    )
    
    return send_email(
        subject=subject,
        recipients=candidate_email,
        html_body=html_body,
        email_type="rejection",
        resume_id=ranking.resume_id,
        user_id=ranking.resume.user_id
    )


def send_candidate_offer_email(ranking, offer_details):
    """
    Sends a job offer email.
    offer_details is a dict containing:
      - 'salary': e.g. '$120,000 / year'
      - 'start_date': e.g. 'July 1, 2026'
      - 'reply_by': e.g. 'June 15, 2026' (optional)
      - 'portal_url': e.g. 'http://...' (optional)
    """
    candidate_name, candidate_email, job_title = _get_candidate_info(ranking)
    
    if not candidate_email:
        return False
        
    subject = f"Job Offer: {job_title} at IntelliHire AI"
    
    html_body = render_template(
        "email/offer.html",
        candidate_name=candidate_name,
        job_title=job_title,
        salary=offer_details.get("salary", "Competitive"),
        start_date=offer_details.get("start_date", "TBD"),
        reply_by=offer_details.get("reply_by", ""),
        portal_url=offer_details.get("portal_url", "")
    )
    
    return send_email(
        subject=subject,
        recipients=candidate_email,
        html_body=html_body,
        email_type="offer",
        resume_id=ranking.resume_id,
        user_id=ranking.resume.user_id
    )


def send_admin_alert_email(event_name, event_details, action_url=None):
    """Sends a system alert email to the admin email address."""
    # Resolve admin email recipient
    admin_email = os.environ.get("ADMIN_EMAIL") or current_app.config.get("MAIL_USERNAME") or "admin@intellihire.ai"
    
    if not admin_email or "@" not in admin_email:
        # Fallback if configuration isn't fully set up yet
        admin_email = "admin@intellihire.ai"
        
    subject = f"IntelliHire Alert: {event_name}"
    
    html_body = render_template(
        "email/admin_alert.html",
        event_name=event_name,
        event_details=event_details,
        action_url=action_url
    )
    
    return send_email(
        subject=subject,
        recipients=admin_email,
        html_body=html_body,
        email_type="admin"
    )
