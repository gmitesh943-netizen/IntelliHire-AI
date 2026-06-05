"""
SQLAlchemy ORM models for IntelliHire AI.
Defines users, resumes, skills, jobs, scores, and recommendations with relationships.
"""
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from database.db import db

# ---------------------------------------------------------------------------
# Role constants (authentication)
# ---------------------------------------------------------------------------
ROLE_ADMIN = "admin"
ROLE_CANDIDATE = "candidate"
VALID_ROLES = {ROLE_ADMIN, ROLE_CANDIDATE}


def _utc_now():
    """Timezone-aware UTC timestamp for model defaults."""
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
class User(db.Model):
    """Registered user (admin or candidate)."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=ROLE_CANDIDATE, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)

    # One user → many resumes
    resumes = db.relationship(
        "Resume",
        back_populates="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def set_password(self, plain_password: str) -> None:
        self.password = generate_password_hash(plain_password)

    def check_password(self, plain_password: str) -> bool:
        return check_password_hash(self.password, plain_password)

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    @property
    def is_candidate(self) -> bool:
        return self.role == ROLE_CANDIDATE

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role})>"


# ---------------------------------------------------------------------------
# Resumes
# ---------------------------------------------------------------------------
class Resume(db.Model):
    """Uploaded resume file linked to a user."""

    __tablename__ = "resumes"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_name = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(512), nullable=False)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=_utc_now)

    # Resume parsing (resume_parser module)
    parsed_text = db.Column(db.Text, nullable=True)
    parsing_status = db.Column(
        db.String(20),
        nullable=False,
        default="pending",
        index=True,
    )
    skill_extraction_status = db.Column(
        db.String(20),
        nullable=False,
        default="pending",
        index=True,
    )

    user = db.relationship("User", back_populates="resumes")
    skills = db.relationship(
        "Skill",
        back_populates="resume",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    scores = db.relationship(
        "CandidateScore",
        back_populates="resume",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    recommendations = db.relationship(
        "Recommendation",
        back_populates="resume",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Resume {self.id} user={self.user_id}>"


# ---------------------------------------------------------------------------
# Skills (extracted from resumes)
# ---------------------------------------------------------------------------
class Skill(db.Model):
    """Skill extracted from a resume."""

    __tablename__ = "skills"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_name = db.Column(db.String(120), nullable=False, index=True)
    confidence_score = db.Column(db.Float, nullable=True, default=0.0)

    resume = db.relationship("Resume", back_populates="skills")

    __table_args__ = (
        db.UniqueConstraint("resume_id", "skill_name", name="uq_resume_skill"),
    )

    def __repr__(self) -> str:
        return f"<Skill {self.skill_name} resume={self.resume_id}>"


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------
class Job(db.Model):
    """Job posting with required skills (stored as comma-separated or JSON text)."""

    __tablename__ = "jobs"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False, index=True)
    description = db.Column(db.Text, nullable=False)
    required_skills = db.Column(db.Text, nullable=False)  # e.g. "Python, Flask, SQL"
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)

    recommendations = db.relationship(
        "Recommendation",
        back_populates="job",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def skills_list(self) -> list[str]:
        """Parse required_skills into a normalized list."""
        return [s.strip() for s in self.required_skills.split(",") if s.strip()]

    def __repr__(self) -> str:
        return f"<Job {self.title}>"


# ---------------------------------------------------------------------------
# Candidate scores (ATS / ML / hiring probability)
# ---------------------------------------------------------------------------
class CandidateScore(db.Model):
    """Scoring results for a parsed resume."""

    __tablename__ = "candidate_scores"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ats_score = db.Column(db.Float, nullable=False, default=0.0)
    ml_score = db.Column(db.Float, nullable=False, default=0.0)
    hiring_probability = db.Column(db.Float, nullable=False, default=0.0)
    prediction_confidence = db.Column(db.Float, nullable=False, default=0.0)
    verdict = db.Column(db.String(50), nullable=True)
    # New fields for job role classification
    predicted_role = db.Column(db.String(50), nullable=True)
    role_confidence = db.Column(db.Float, nullable=False, default=0.0)

    resume = db.relationship("Resume", back_populates="scores")

    def __repr__(self) -> str:
        return f"<CandidateScore resume={self.resume_id} prob={self.hiring_probability}>"


# ---------------------------------------------------------------------------
# Recommendations (resume ↔ job match)
# ---------------------------------------------------------------------------
class Recommendation(db.Model):
    """Match between a resume and a job posting."""

    __tablename__ = "recommendations"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id = db.Column(
        db.Integer,
        db.ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    match_percentage = db.Column(db.Float, nullable=False, default=0.0)

    resume = db.relationship("Resume", back_populates="recommendations")
    job = db.relationship("Job", back_populates="recommendations")

    __table_args__ = (
        db.UniqueConstraint("resume_id", "job_id", name="uq_resume_job_recommendation"),
    )

    def __repr__(self) -> str:
        return f"<Recommendation resume={self.resume_id} job={self.job_id} {self.match_percentage}%>"


# ---------------------------------------------------------------------------
# Candidate Profile (extracted contact & structured info)
# ---------------------------------------------------------------------------
class CandidateProfile(db.Model):
    """Extracted contact and profile information for a candidate resume."""

    __tablename__ = "candidate_profiles"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    name = db.Column(db.String(255), nullable=True)
    email = db.Column(db.String(255), nullable=True)
    phone = db.Column(db.String(50), nullable=True)
    education = db.Column(db.Text, nullable=True)
    experience = db.Column(db.Integer, nullable=True, default=0)  # Years of experience
    certifications = db.Column(db.Text, nullable=True)
    linkedin = db.Column(db.String(255), nullable=True)
    github = db.Column(db.String(255), nullable=True)

    # Confidence scores for extraction
    name_confidence = db.Column(db.Float, nullable=True, default=0.0)
    email_confidence = db.Column(db.Float, nullable=True, default=0.0)
    phone_confidence = db.Column(db.Float, nullable=True, default=0.0)
    education_confidence = db.Column(db.Float, nullable=True, default=0.0)
    experience_confidence = db.Column(db.Float, nullable=True, default=0.0)

    resume = db.relationship("Resume", backref=db.backref("profile", uselist=False, cascade="all, delete-orphan"))

    def __repr__(self) -> str:
        return f"<CandidateProfile name={self.name} resume_id={self.resume_id}>"


# ---------------------------------------------------------------------------
# AI Analysis (OpenAI API results)
# ---------------------------------------------------------------------------
class AIAnalysis(db.Model):
    """AI-generated quality analysis and ATS scoring for a candidate's resume."""

    __tablename__ = "ai_analyses"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    
    # Analysis outputs
    resume_summary = db.Column(db.Text, nullable=True)
    ats_score = db.Column(db.Integer, nullable=True, default=0)
    strengths = db.Column(db.Text, nullable=True)                  # Stored as serialized JSON list
    weaknesses = db.Column(db.Text, nullable=True)                 # Stored as serialized JSON list
    missing_skills = db.Column(db.Text, nullable=True)             # Stored as serialized JSON list
    improvement_suggestions = db.Column(db.Text, nullable=True)    # Stored as serialized JSON list
    career_suggestions = db.Column(db.Text, nullable=True)         # Stored as serialized JSON list
    hiring_insights = db.Column(db.Text, nullable=True)
    
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)

    resume = db.relationship("Resume", backref=db.backref("ai_analysis", uselist=False, cascade="all, delete-orphan"))

    def __repr__(self) -> str:
        return f"<AIAnalysis resume_id={self.resume_id} ats_score={self.ats_score}>"


# ---------------------------------------------------------------------------
# Candidate Rankings (relative to specific job)
# ---------------------------------------------------------------------------
class CandidateRanking(db.Model):
    """Calculated overall score, rank, and shortlist status for a candidate relative to a job."""

    __tablename__ = "candidate_rankings"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id = db.Column(
        db.Integer,
        db.ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=True,  # Nullable for global leaderboard/rankings
        index=True,
    )
    ats_score = db.Column(db.Float, nullable=False, default=0.0)
    ml_score = db.Column(db.Float, nullable=False, default=0.0)
    skills_match = db.Column(db.Float, nullable=False, default=0.0)
    experience_score = db.Column(db.Float, nullable=False, default=0.0)
    education_score = db.Column(db.Float, nullable=False, default=0.0)
    total_score = db.Column(db.Float, nullable=False, default=0.0, index=True)
    rank = db.Column(db.Integer, nullable=False, default=0)
    is_shortlisted = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    resume = db.relationship("Resume", backref=db.backref("rankings", lazy="dynamic", cascade="all, delete-orphan"))
    job = db.relationship("Job", backref=db.backref("rankings", lazy="dynamic", cascade="all, delete-orphan"))

    __table_args__ = (
        db.UniqueConstraint("resume_id", "job_id", name="uq_resume_job_ranking"),
    )

    def __repr__(self) -> str:
        return f"<CandidateRanking resume={self.resume_id} job={self.job_id} score={self.total_score} rank={self.rank}>"


# ---------------------------------------------------------------------------
# Rank History (logging rank changes over time)
# ---------------------------------------------------------------------------
class RankHistory(db.Model):
    """Historical logging of a candidate's rank position."""

    __tablename__ = "rank_histories"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id = db.Column(
        db.Integer,
        db.ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    rank = db.Column(db.Integer, nullable=False)
    total_score = db.Column(db.Float, nullable=False)
    recorded_at = db.Column(db.DateTime, nullable=False, default=_utc_now)

    resume = db.relationship("Resume", backref=db.backref("rank_history", lazy="dynamic", cascade="all, delete-orphan"))
    job = db.relationship("Job", backref=db.backref("rank_history", lazy="dynamic", cascade="all, delete-orphan"))

    def __repr__(self) -> str:
        return f"<RankHistory resume={self.resume_id} job={self.job_id} rank={self.rank} date={self.recorded_at}>"


# ---------------------------------------------------------------------------
# AI Interview Sessions (questions generated from resumes)
# ---------------------------------------------------------------------------
class InterviewSession(db.Model):
    """Stores generated interview question sets for a candidate resume."""

    __tablename__ = "interview_sessions"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_role = db.Column(db.String(100), nullable=False)
    difficulty = db.Column(db.String(20), nullable=False)  # Beginner, Intermediate, Advanced
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)
    questions_data = db.Column(db.Text, nullable=False)  # JSON-serialized payload of questions

    resume = db.relationship("Resume", backref=db.backref("interviews", lazy="dynamic", cascade="all, delete-orphan"))

    def get_questions(self) -> dict:
        """Helper to deserialize questions JSON."""
        import json
        try:
            return json.loads(self.questions_data)
        except (ValueError, TypeError):
            return {}

    def __repr__(self) -> str:
        return f"<InterviewSession resume={self.resume_id} role={self.job_role} diff={self.difficulty}>"


# ---------------------------------------------------------------------------
# Chatbot Sessions (conversation containers)
# ---------------------------------------------------------------------------
class ChatSession(db.Model):
    """A chatbot conversation session for a user."""

    __tablename__ = "chat_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    persona = db.Column(db.String(30), nullable=False, default="candidate")  # 'candidate' or 'hr'
    title = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    user = db.relationship("User", backref=db.backref("chat_sessions", lazy="dynamic", cascade="all, delete-orphan"))
    messages = db.relationship(
        "ChatMessage",
        back_populates="session",
        lazy="dynamic",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )

    def message_count(self) -> int:
        return self.messages.count()

    def __repr__(self) -> str:
        return f"<ChatSession id={self.id} user={self.user_id} persona={self.persona}>"


# ---------------------------------------------------------------------------
# Chatbot Messages (individual turns)
# ---------------------------------------------------------------------------
class ChatMessage(db.Model):
    """A single message turn within a chatbot session."""

    __tablename__ = "chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(
        db.Integer,
        db.ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = db.Column(db.String(20), nullable=False)  # 'user' or 'assistant'
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)

    session = db.relationship("ChatSession", back_populates="messages")

    def __repr__(self) -> str:
        return f"<ChatMessage session={self.session_id} role={self.role}>"


# ---------------------------------------------------------------------------
# Skill Gap Analysis
# ---------------------------------------------------------------------------
class SkillGapAnalysis(db.Model):
    """Stores comparison and gap analysis between a resume and a job posting."""

    __tablename__ = "skill_gap_analyses"

    id = db.Column(db.Integer, primary_key=True)
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_id = db.Column(
        db.Integer,
        db.ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    matching_skills = db.Column(db.Text, nullable=True)  # JSON-serialized list of strings
    missing_skills = db.Column(db.Text, nullable=True)   # JSON-serialized list of strings
    learning_path = db.Column(db.Text, nullable=True)    # Markdown text
    suggested_technologies = db.Column(db.Text, nullable=True)  # JSON-serialized list of strings
    career_roadmap = db.Column(db.Text, nullable=True)    # Markdown text
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    resume = db.relationship(
        "Resume",
        backref=db.backref("skill_gap_analyses", lazy="dynamic", cascade="all, delete-orphan"),
    )
    job = db.relationship(
        "Job",
        backref=db.backref("skill_gap_analyses", lazy="dynamic", cascade="all, delete-orphan"),
    )




# Duplicate RankHistory block removed


# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Duplicate SkillGapAnalysis block removed


# ---------------------------------------------------------------------------
# Email logs (auditability, troubleshooting, and delivery tracking)
# ---------------------------------------------------------------------------
class EmailLog(db.Model):
    """Logs sent emails and their delivery status."""

    __tablename__ = "email_logs"

    id = db.Column(db.Integer, primary_key=True)
    recipient = db.Column(db.String(255), nullable=False, index=True)
    subject = db.Column(db.String(255), nullable=False)
    email_type = db.Column(db.String(50), nullable=False, index=True)  # 'shortlist', 'interview', 'rejection', 'offer', 'admin'
    status = db.Column(db.String(20), nullable=False, default="sent", index=True)  # 'sent', 'failed'
    error_message = db.Column(db.Text, nullable=True)
    sent_at = db.Column(db.DateTime, nullable=False, default=_utc_now)
    
    # Optional relationships to associate logs with candidate records
    resume_id = db.Column(
        db.Integer,
        db.ForeignKey("resumes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    resume = db.relationship("Resume", backref=db.backref("email_logs", lazy="dynamic"))
    user = db.relationship("User", backref=db.backref("email_logs", lazy="dynamic"))

    def __repr__(self) -> str:
        return f"<EmailLog id={self.id} recipient={self.recipient} type={self.email_type} status={self.status}>"

