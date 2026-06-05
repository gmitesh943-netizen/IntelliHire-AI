"""
recommendation/recommender.py
Core job recommendation engine for IntelliHire AI.
Uses TF-IDF vectorization + cosine similarity to match resumes to jobs.
"""
import logging
from typing import List, Dict, Any

from recommendation.vectorizer import JobVectorizer
from recommendation.similarity_engine import compute_cosine_similarity
from recommendation.ranking import rank_jobs

from database.models import Job, Recommendation, Resume, db

logger = logging.getLogger(__name__)


class JobRecommender:
    """Core recommendation engine.

    Workflow:
    1. Load all active jobs from the DB.
    2. Fit a TF-IDF vectorizer on the job descriptions.
    3. Retrieve the resume text (already parsed by the resume parser).
    4. Transform the resume into the same TF-IDF space.
    5. Compute cosine similarity between the resume vector and each job vector.
    6. Rank the jobs using ``rank_jobs`` and persist the top N results.
    """

    def __init__(self, top_n: int = 10, min_match: float = 0.0):
        self.top_n = top_n
        self.min_match = min_match
        self.vectorizer = JobVectorizer()

    def _load_jobs(self) -> List[Job]:
        """Fetch all job postings from the database."""
        return Job.query.all()

    def _prepare_vectors(self, jobs: List[Job]):
        """Fit the TF-IDF vectorizer on job descriptions and return the matrix."""
        job_texts = [
            f"{job.title} {job.description} {job.required_skills or ''}"
            for job in jobs
        ]
        self.vectorizer.fit(job_texts)
        return self.vectorizer.transform_jobs(job_texts)

    def _resume_vector(self, resume: Resume):
        """Transform a resume's parsed text into the TF-IDF space."""
        text = resume.parsed_text or ""
        if not text.strip():
            raise ValueError("Resume has no parsed text – ensure the parser ran successfully.")
        return self.vectorizer.transform(text)

    def recommend(
        self,
        resume_id: int,
        limit: int = 10,
        location: str = None,
        min_salary: int = None,
        skills: list = None,
    ) -> List[Dict[str, Any]]:
        """Generate job recommendations for a given resume ID.

        Args:
            resume_id: Primary key of the Resume record.
            limit: Maximum number of recommendations to return.
            location: Optional location keyword filter.
            min_salary: Optional minimum salary filter.
            skills: Optional list of required skill keywords.

        Returns:
            List of dicts with keys: job_id, title, description,
            required_skills, match_percentage, confidence_score.
        """
        resume = Resume.query.get_or_404(resume_id)
        jobs = self._load_jobs()

        if not jobs:
            logger.warning("No jobs in database – recommendations will be empty.")
            return []

        # --- Apply pre-filters (location / skills keyword) ---
        if location:
            loc_lower = location.lower()
            jobs = [j for j in jobs if loc_lower in (j.description or "").lower()
                    or loc_lower in (j.title or "").lower()]

        if skills:
            def _has_skills(job):
                combined = f"{job.description or ''} {job.required_skills or ''}".lower()
                return all(s.lower() in combined for s in skills)
            jobs = [j for j in jobs if _has_skills(j)]

        if not jobs:
            return []

        # --- Vectorise and score ---
        job_matrix = self._prepare_vectors(jobs)
        resume_vec = self._resume_vector(resume)
        sims = compute_cosine_similarity(resume_vec, job_matrix)

        # Rank with the requested limit
        ranked = rank_jobs(sims, jobs, top_n=limit, min_match=self.min_match)

        # --- Persist recommendations (replace existing) ---
        Recommendation.query.filter_by(resume_id=resume_id).delete()
        for rec in ranked:
            db.session.add(
                Recommendation(
                    resume_id=resume_id,
                    job_id=rec["job_id"],
                    match_percentage=rec["match_percentage"],
                )
            )
        db.session.commit()
        logger.info("Generated %d recommendations for resume %s", len(ranked), resume_id)
        return ranked
