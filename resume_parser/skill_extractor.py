"""
Skill Extraction Module for IntelliHire AI.
Coordinates text preprocessing, spaCy NLP analysis, confidence scoring, and database storage.
"""
import logging
from database.db import db
from database.models import Resume, Skill
from resume_parser.preprocessing import preprocess_pipeline
from resume_parser.nlp_engine import NLPEngine

logger = logging.getLogger(__name__)

# Constants for Skill Extraction Status
STATUS_PENDING = "pending"
STATUS_PROCESSING = "processing"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"

def calculate_confidence_score(tech_name: str, matches: list, raw_text: str) -> float:
    """
    Calculate an intelligent confidence score for an extracted skill.
    
    Factors considered:
    1. Base Match Score: 0.55
    2. Frequency Bonus: +0.08 per extra mention (capped at +0.24)
    3. Section/Context Contextual Bonus:
       - Matches near words like "skills", "languages", "technologies" indicate a dedicated skills section: +0.15
       - Matches near words like "years", "experience", "developed", "built", "implemented" indicate active project usage: +0.10
    4. Text position: Appears in the top 20% of the resume (often introduction or skills list): +0.05
    
    Capped between 0.30 and 0.99.
    """
    if not matches:
        return 0.0
    
    base_score = 0.55
    
    # 1. Frequency Bonus
    count = len(matches)
    frequency_bonus = min((count - 1) * 0.08, 0.24)
    
    # 2. Contextual Bonus (Check sentences of matches)
    context_bonus = 0.0
    skills_section_words = {"skills", "proficiencies", "expert", "technologies", "languages", "toolkit", "stack"}
    project_experience_words = {"experience", "developed", "built", "designed", "implemented", "project", "years", "work"}
    
    has_skills_context = False
    has_project_context = False
    
    for match in matches:
        sentence_lower = match.get("sentence", "").lower()
        
        # Check if the match is in a sentence that mentions technical skills list
        if any(word in sentence_lower for word in skills_section_words):
            has_skills_context = True
        
        # Check if match is in an active experience description
        if any(word in sentence_lower for word in project_experience_words):
            has_project_context = True

    if has_skills_context:
        context_bonus += 0.15
    if has_project_context:
        context_bonus += 0.10
        
    # 3. Position Bonus (check if first mention is in the upper part of the resume)
    position_bonus = 0.0
    first_match_start = matches[0].get("start_char", 0)
    if len(raw_text) > 0 and (first_match_start / len(raw_text)) < 0.25:
        position_bonus = 0.05
        
    # Total Score Calculation
    total_score = base_score + frequency_bonus + context_bonus + position_bonus
    
    # Cap between 0.30 and 0.99
    final_score = max(0.30, min(total_score, 0.99))
    return round(final_score, 2)

def extract_and_save_skills(resume_id: int) -> tuple[bool, str]:
    """
    Extract skills from a parsed resume and persist them to the database.
    
    Steps:
    1. Fetch resume and set status to processing.
    2. Normalize and clean the parsed text.
    3. Use NLPEngine to match technical terms.
    4. Calculate confidence scores based on occurrences and contexts.
    5. Clean up old skills for this resume and save new ones with scores.
    6. Set resume status to completed.
    """
    resume = Resume.query.get(resume_id)
    if not resume:
        return False, "Resume not found."
    
    if not resume.parsed_text:
        return False, "Resume has no parsed text. Parse the resume first."
        
    # Mark status as processing
    resume.skill_extraction_status = STATUS_PROCESSING
    db.session.commit()
    
    try:
        raw_text = resume.parsed_text
        
        # Use our pre-processing pipeline for text normalization
        # Note: Preprocessing pipeline removes stopwords and cleans text,
        # but we run NLP matching on slightly cleaner text to let spaCy tokenize and match phrases.
        nlp_engine = NLPEngine()
        matches = nlp_engine.extract_matched_technologies(raw_text)
        
        if not matches:
            # No skills matched, but processing completed successfully
            # Delete any previous skills
            Skill.query.filter_by(resume_id=resume_id).delete()
            resume.skill_extraction_status = STATUS_COMPLETED
            db.session.commit()
            return True, "Skill extraction complete. No matching technologies detected."
            
        # Group matches by technology name
        tech_groups = {}
        for m in matches:
            tech_name = m["tech_name"]
            if tech_name not in tech_groups:
                tech_groups[tech_name] = []
            tech_groups[tech_name].append(m)
            
        # Calculate confidence scores and prepare database records
        extracted_skills = []
        for tech_name, match_list in tech_groups.items():
            confidence = calculate_confidence_score(tech_name, match_list, raw_text)
            extracted_skills.append({
                "name": tech_name,
                "confidence": confidence
            })
            
        # Clear old skills and insert new ones
        Skill.query.filter_by(resume_id=resume_id).delete()
        
        for skill_data in extracted_skills:
            new_skill = Skill(
                resume_id=resume_id,
                skill_name=skill_data["name"],
                confidence_score=skill_data["confidence"]
            )
            db.session.add(new_skill)
            
        resume.skill_extraction_status = STATUS_COMPLETED
        db.session.commit()
        
        logger.info(
            "Extracted %d skills for resume id=%d: %s",
            len(extracted_skills),
            resume_id,
            ", ".join([s["name"] for s in extracted_skills])
        )
        return True, f"Successfully extracted {len(extracted_skills)} technical skills."
        
    except Exception as exc:
        logger.exception("Skill extraction failed for resume id=%d", resume_id)
        resume.skill_extraction_status = STATUS_FAILED
        db.session.commit()
        return False, f"Skill extraction error: {exc}"
