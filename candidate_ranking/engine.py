import logging
from datetime import datetime, timezone
from typing import List, Dict, Optional

from database.db import db
from database.models import CandidateRanking, RankHistory, Resume, Job, CandidateScore
from ml_model.predictor import get_predictor
from ml_model.preprocessing import _parse_education_level

logger = logging.getLogger(__name__)

# Weight configurations for overall ranking
WEIGHT_ATS = 0.20
WEIGHT_ML = 0.30
WEIGHT_SKILLS = 0.25
WEIGHT_EXPERIENCE = 0.15
WEIGHT_EDUCATION = 0.10

# Automatic shortlisting threshold score
SHORTLIST_THRESHOLD = 70.0

class RankingEngine:
    """Core ranking engine.

    Calculates weighted matching scores, ranks candidates (either globally or
    relative to a specific job vacancy), performs automatic shortlisting, and
    records rank history for tracking candidates.
    """

    def __init__(self):
        pass

    def _ensure_scores_calculated(self, resume: Resume) -> CandidateScore:
        """Helper to retrieve or calculate on-demand the ML scores for a resume."""
        score = CandidateScore.query.filter_by(resume_id=resume.id).first()
        if not score:
            try:
                predictor = get_predictor()
                res = predictor.predict(resume.id)
                
                ats_val = 0.0
                if resume.ai_analysis and resume.ai_analysis.ats_score:
                    ats_val = float(resume.ai_analysis.ats_score)

                score = CandidateScore(
                    resume_id=resume.id,
                    ats_score=ats_val,
                    ml_score=res.get("ml_score", 0.0),
                    hiring_probability=res.get("hiring_probability", 0.0),
                    prediction_confidence=res.get("confidence_score", 0.0),
                    verdict=res.get("verdict", "Reject"),
                    predicted_role=res.get("predicted_role"),
                    role_confidence=res.get("role_confidence", 0.0)
                )
                db.session.add(score)
                db.session.commit()
                logger.info("Auto-calculated score for resume %d: ML Score=%s", resume.id, score.ml_score)
            except Exception as e:
                db.session.rollback()
                logger.error("Failed to automatically generate scores for resume %d: %s", resume.id, e)
                # Return temporary stub in case of error
                score = CandidateScore(
                    resume_id=resume.id,
                    ats_score=0.0,
                    ml_score=0.0,
                    hiring_probability=0.0,
                    prediction_confidence=0.0,
                    verdict="Reject"
                )
        return score

    def calculate_candidate_score(self, resume: Resume, job: Optional[Job] = None) -> Dict[str, float]:
        """Calculate score components (ATS, ML, Skills, Exp, Edu) and overall total score."""
        # Ensure profile details exist
        profile = resume.profile
        experience_years = float(profile.experience) if profile and profile.experience else 0.0
        education_text = profile.education if profile else ""
        
        # 1. ATS Score (from AI Analysis if available, else CandidateScore)
        score_model = self._ensure_scores_calculated(resume)
        ats_score = float(resume.ai_analysis.ats_score) if (resume.ai_analysis and resume.ai_analysis.ats_score is not None) else score_model.ats_score

        # 2. ML Score (Hiring probability from predictor)
        ml_score = score_model.hiring_probability

        # 3. Skills Match Score
        candidate_skills = {s.skill_name.lower().strip() for s in resume.skills.all() if s.skill_name}
        if job:
            required_skills = [s.lower().strip() for s in job.skills_list() if s.strip()]
            if required_skills:
                matching_skills = [s for s in required_skills if s in candidate_skills]
                skills_match = (len(matching_skills) / len(required_skills)) * 100.0
            else:
                skills_match = 100.0  # Job requires no specific skills
        else:
            # Global/General score: scale based on technical skills count (cap at 10 skills)
            skills_match = min(len(candidate_skills) / 10.0, 1.0) * 100.0

        # 4. Experience Score (Scale years to score, cap at 10 years for 100%)
        experience_score = min(experience_years / 10.0, 1.0) * 100.0

        # 5. Education Score (Scale level to score, level 0-4 mapped to 0-100%)
        edu_level = _parse_education_level(education_text)
        education_score = (edu_level / 4.0) * 100.0

        # 6. Overall Weighted Total Score
        total_score = (
            (ats_score * WEIGHT_ATS) +
            (ml_score * WEIGHT_ML) +
            (skills_match * WEIGHT_SKILLS) +
            (experience_score * WEIGHT_EXPERIENCE) +
            (education_score * WEIGHT_EDUCATION)
        )
        total_score = round(total_score, 1)

        return {
            "ats_score": ats_score,
            "ml_score": ml_score,
            "skills_match": round(skills_match, 1),
            "experience_score": round(experience_score, 1),
            "education_score": round(education_score, 1),
            "total_score": total_score
        }

    def rank_candidates(self, job_id: Optional[int] = None) -> List[CandidateRanking]:
        """Rank all parsed candidates, update current rankings, log history, and auto-shortlist.

        Args:
            job_id: ID of the job to rank candidates against (None for global leaderboard)
        Returns:
            List of updated CandidateRanking instances.
        """
        # Fetch all resumes that are fully parsed (completed)
        resumes = Resume.query.filter_by(parsing_status="completed").all()
        if not resumes:
            logger.warning("No parsed resumes available for candidate ranking.")
            return []

        job = db.session.get(Job, job_id) if job_id else None

        # 1. Calculate scores for all candidates
        scored_candidates = []
        for resume in resumes:
            scores = self.calculate_candidate_score(resume, job)
            scored_candidates.append({
                "resume": resume,
                "scores": scores
            })

        # 2. Sort by total_score descending
        scored_candidates.sort(key=lambda x: x["scores"]["total_score"], reverse=True)

        rankings = []
        # 3. Save ranks and history
        for i, item in enumerate(scored_candidates):
            resume = item["resume"]
            scores = item["scores"]
            rank_pos = i + 1

            # Check if ranking record already exists for this resume + job
            ranking = CandidateRanking.query.filter_by(resume_id=resume.id, job_id=job_id).first()
            
            # Auto-shortlisting decision
            should_shortlist = scores["total_score"] >= SHORTLIST_THRESHOLD

            if ranking:
                # Update existing ranking features
                ranking.ats_score = scores["ats_score"]
                ranking.ml_score = scores["ml_score"]
                ranking.skills_match = scores["skills_match"]
                ranking.experience_score = scores["experience_score"]
                ranking.education_score = scores["education_score"]
                ranking.total_score = scores["total_score"]
                ranking.rank = rank_pos
                # Keep manual shortlisting if already set, else auto-shortlist
                if not ranking.is_shortlisted:
                    ranking.is_shortlisted = should_shortlist
                ranking.updated_at = datetime.now(timezone.utc)
            else:
                # Create new ranking record
                ranking = CandidateRanking(
                    resume_id=resume.id,
                    job_id=job_id,
                    ats_score=scores["ats_score"],
                    ml_score=scores["ml_score"],
                    skills_match=scores["skills_match"],
                    experience_score=scores["experience_score"],
                    education_score=scores["education_score"],
                    total_score=scores["total_score"],
                    rank=rank_pos,
                    is_shortlisted=should_shortlist
                )
                db.session.add(ranking)

            # Record in Rank History table
            history = RankHistory(
                resume_id=resume.id,
                job_id=job_id,
                rank=rank_pos,
                total_score=scores["total_score"]
            )
            db.session.add(history)
            rankings.append(ranking)

        try:
            db.session.commit()
            logger.info("Successfully ranked %d candidates for job_id: %s", len(rankings), job_id)
        except Exception as e:
            db.session.rollback()
            logger.error("Failed to save rankings for job_id %s: %s", job_id, e)

        return rankings
