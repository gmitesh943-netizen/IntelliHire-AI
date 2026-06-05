"""
Candidate Information Extractor for IntelliHire AI.
Coordinates text cleaning, regex matching, and spaCy NLP entity extraction.
Calculates confidence scores and persists structured profiles to the database.
"""
import logging
from database.db import db
from database.models import Resume, CandidateProfile
from resume_parser.regex_patterns import (
    find_email,
    find_phone,
    find_linkedin,
    find_github,
    find_experience_years,
    find_certifications
)
from resume_parser.entity_extractor import EntityExtractor

logger = logging.getLogger(__name__)

def extract_and_save_profile(resume_id: int) -> tuple[bool, str]:
    """
    Perform a complete extraction of candidate profile details from a resume.
    
    Workflow:
    1. Fetch parsed resume text.
    2. Extract email, phone, LinkedIn, GitHub, certifications, and experience using regex rules.
    3. Extract candidate name and academic details using NLP entity extraction.
    4. Save or update the CandidateProfile record in the database.
    
    Returns:
        (success, message) tuple.
    """
    resume = Resume.query.get(resume_id)
    if not resume:
        return False, "Resume not found."
        
    if not resume.parsed_text:
        return False, "Resume has not been parsed yet. Parse the resume text first."
        
    try:
        text = resume.parsed_text
        
        # 1. Run Regex Extractions
        email = find_email(text)
        phone = find_phone(text)
        linkedin = find_linkedin(text)
        github = find_github(text)
        experience = find_experience_years(text)
        certs = find_certifications(text)
        
        # 2. Run NLP Entity Extractions
        nlp_extractor = EntityExtractor()
        name, name_conf = nlp_extractor.extract_name(text)
        education, edu_conf = nlp_extractor.extract_education(text)
        
        # 3. Calculate Regex Field Confidences
        email_conf = 0.99 if email else 0.0
        phone_conf = 0.95 if phone else 0.0
        
        # Experience confidence: 0.90 if matched pattern, 0.40 if fallback zero/none
        exp_conf = 0.90 if experience > 0 else 0.30
        
        # Format lists to comma-separated text strings for DB storage
        certs_str = ", ".join(certs) if certs else None
        
        # 4. Save/Update Profile in Database
        profile = CandidateProfile.query.filter_by(resume_id=resume_id).first()
        if not profile:
            profile = CandidateProfile(resume_id=resume_id)
            db.session.add(profile)
            
        profile.name = name or "Unknown Candidate"
        profile.email = email
        profile.phone = phone
        profile.education = education
        profile.experience = experience
        profile.certifications = certs_str
        profile.linkedin = linkedin
        profile.github = github
        
        # Store confidences
        profile.name_confidence = name_conf
        profile.email_confidence = email_conf
        profile.phone_confidence = phone_conf
        profile.education_confidence = edu_conf
        profile.experience_confidence = exp_conf
        
        db.session.commit()
        
        logger.info(
            "Extracted profile for resume id=%d: name=%s, email=%s, phone=%s",
            resume_id, name, email, phone
        )
        return True, "Successfully extracted candidate profile details."
        
    except Exception as exc:
        logger.exception("Profile information extraction failed for resume id=%d", resume_id)
        db.session.rollback()
        return False, f"Information extraction error: {exc}"
