"""
CRUD operation examples for IntelliHire AI database models.
Use these patterns in routes, services, and background tasks.
"""
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from database.db import db
from database.models import (
    CandidateScore,
    Job,
    Recommendation,
    Resume,
    ROLE_CANDIDATE,
    Skill,
    User,
)


# ---------------------------------------------------------------------------
# Users — Create, Read, Update, Delete
# ---------------------------------------------------------------------------
def create_user(full_name: str, email: str, password: str, role: str = ROLE_CANDIDATE) -> User:
    """Create a new user with hashed password."""
    user = User(full_name=full_name, email=email.lower().strip(), role=role)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def get_user_by_email(email: str) -> User | None:
    """Read user by email."""
    return User.query.filter_by(email=email.lower().strip()).first()


def get_user_by_id(user_id: int) -> User | None:
    """Read user by primary key."""
    return db.session.get(User, user_id)


def update_user(user: User, **kwargs) -> User:
    """Update user fields (e.g. full_name). Password via set_password separately."""
    for key, value in kwargs.items():
        if hasattr(user, key) and key != "password":
            setattr(user, key, value)
    db.session.commit()
    return user


def delete_user(user_id: int) -> bool:
    """Delete user and cascaded resumes/skills/recommendations."""
    user = db.session.get(User, user_id)
    if not user:
        return False
    db.session.delete(user)
    db.session.commit()
    return True


# ---------------------------------------------------------------------------
# Resumes
# ---------------------------------------------------------------------------
def create_resume(user_id: int, file_name: str, file_path: str) -> Resume:
    """Create resume record for an uploaded file."""
    resume = Resume(user_id=user_id, file_name=file_name, file_path=file_path)
    db.session.add(resume)
    db.session.commit()
    return resume


def get_resumes_by_user(user_id: int) -> list[Resume]:
    """List all resumes for a user."""
    return Resume.query.filter_by(user_id=user_id).order_by(Resume.uploaded_at.desc()).all()


def delete_resume(resume_id: int) -> bool:
    """Delete a resume and related skills/scores/recommendations."""
    resume = db.session.get(Resume, resume_id)
    if not resume:
        return False
    db.session.delete(resume)
    db.session.commit()
    return True


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------
def add_skill(resume_id: int, skill_name: str) -> Skill:
    """Add a skill to a resume (ignores duplicates via unique constraint)."""
    skill = Skill(resume_id=resume_id, skill_name=skill_name.strip())
    db.session.add(skill)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return Skill.query.filter_by(resume_id=resume_id, skill_name=skill_name.strip()).first()
    return skill


def get_skills_for_resume(resume_id: int) -> list[Skill]:
    """Read all skills for a resume."""
    return Skill.query.filter_by(resume_id=resume_id).all()


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------
def create_job(title: str, description: str, required_skills: str) -> Job:
    """Create a job posting."""
    job = Job(title=title, description=description, required_skills=required_skills)
    db.session.add(job)
    db.session.commit()
    return job


def get_all_jobs() -> list[Job]:
    """Read all jobs ordered by newest first."""
    return Job.query.order_by(Job.created_at.desc()).all()


def get_job_by_id(job_id: int) -> Job | None:
    return db.session.get(Job, job_id)


# ---------------------------------------------------------------------------
# Candidate scores
# ---------------------------------------------------------------------------
def create_candidate_score(
    resume_id: int,
    ats_score: float,
    ml_score: float,
    hiring_probability: float,
) -> CandidateScore:
    """Store ATS/ML scoring results for a resume."""
    score = CandidateScore(
        resume_id=resume_id,
        ats_score=ats_score,
        ml_score=ml_score,
        hiring_probability=hiring_probability,
    )
    db.session.add(score)
    db.session.commit()
    return score


def get_latest_score(resume_id: int) -> CandidateScore | None:
    """Read the most recent score for a resume."""
    return (
        CandidateScore.query.filter_by(resume_id=resume_id)
        .order_by(CandidateScore.id.desc())
        .first()
    )


# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------
def create_recommendation(resume_id: int, job_id: int, match_percentage: float) -> Recommendation:
    """Create or update job match recommendation."""
    existing = Recommendation.query.filter_by(resume_id=resume_id, job_id=job_id).first()
    if existing:
        existing.match_percentage = match_percentage
        db.session.commit()
        return existing
    rec = Recommendation(
        resume_id=resume_id,
        job_id=job_id,
        match_percentage=match_percentage,
    )
    db.session.add(rec)
    db.session.commit()
    return rec


def get_recommendations_for_resume(resume_id: int) -> list[Recommendation]:
    """Read all job recommendations for a resume, highest match first."""
    return (
        Recommendation.query.filter_by(resume_id=resume_id)
        .order_by(Recommendation.match_percentage.desc())
        .all()
    )


# ---------------------------------------------------------------------------
# Safe commit helper
# ---------------------------------------------------------------------------
def safe_commit() -> tuple[bool, str | None]:
    """
    Commit session with error handling.
    Returns (success, error_message).
    """
    try:
        db.session.commit()
        return True, None
    except SQLAlchemyError as exc:
        db.session.rollback()
        return False, str(exc)
