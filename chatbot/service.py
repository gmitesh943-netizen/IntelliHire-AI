"""
AI Chatbot Service — persona-based conversations backed by OpenAI GPT.

Two personas are supported:
  • 'candidate' → Career Success Guide (resume guidance, job tips)
  • 'hr'        → HR Talent Co-Pilot (analytics, hiring strategy)

Falls back to rules-based responses when OPENAI_API_KEY is absent.
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone

from security import normalize_multiline_text, sanitize_text, redact_secrets

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Persona system prompts
# ---------------------------------------------------------------------------
_CANDIDATE_SYSTEM = """You are the **Career Success Guide** — an expert AI career coach embedded in IntelliHire AI.

Your job is to help candidates:
- Improve their resumes and cover letters
- Understand their ATS score and how to boost it
- Discover the best-fit job roles for their skills
- Prepare for technical and behavioral interviews
- Plan their career growth

Tone: warm, encouraging, actionable, concise.
Format: use markdown bullets and headers where helpful; keep replies focused.
When resume context is provided, reference it specifically."""

_HR_SYSTEM = """You are the **HR Talent Co-Pilot** — an expert AI assistant for HR professionals and hiring managers on the IntelliHire AI platform.

Your job is to help HR teams:
- Shortlist and compare candidates efficiently
- Understand candidate ATS/ML scores and what they mean
- Draft job descriptions and interview rubrics
- Advise on unbiased, data-driven hiring decisions
- Answer questions about recruitment best practices

Tone: professional, precise, data-oriented.
Format: use markdown tables and bullets for structured information.
When system analytics context is provided, reference specific figures."""

PERSONAS: dict[str, str] = {
    "candidate": _CANDIDATE_SYSTEM,
    "hr": _HR_SYSTEM,
}

# ---------------------------------------------------------------------------
# Rules-based fallback responses (no API key)
# ---------------------------------------------------------------------------
_CANDIDATE_FALLBACK: list[tuple[re.Pattern, str]] = [
    (re.compile(r"resume|cv", re.I),
     "**Resume Tips**\n- Keep it to 1–2 pages\n- Use strong action verbs\n- Quantify achievements (e.g. *Reduced load time by 40%*)\n- Include relevant keywords from the job description"),
    (re.compile(r"interview|question", re.I),
     "**Interview Preparation**\n- Research the company and role thoroughly\n- Use the STAR method (Situation, Task, Action, Result) for behavioral questions\n- Prepare 3–5 questions to ask the interviewer\n- Practice out loud, not just in your head"),
    (re.compile(r"ats|score|keyword", re.I),
     "**Improving Your ATS Score**\n- Mirror the exact keywords from the job posting\n- Use standard section headings (Experience, Education, Skills)\n- Avoid tables, graphics, and unusual fonts\n- Save as PDF unless the job portal specifies otherwise"),
    (re.compile(r"skill|learn|course", re.I),
     "**Skill Development**\n- Focus on the top 3 skills missing from your target roles\n- Platforms: Coursera, Udemy, freeCodeCamp, LinkedIn Learning\n- Build portfolio projects that demonstrate the skill end-to-end"),
    (re.compile(r"job|role|career|apply", re.I),
     "**Job Search Strategy**\n- Apply to roles where you meet 70–80% of requirements\n- Customise your resume for each application\n- Network on LinkedIn — 70% of jobs are filled through referrals\n- Track applications in a spreadsheet to follow up effectively"),
]

_HR_FALLBACK: list[tuple[re.Pattern, str]] = [
    (re.compile(r"shortlist|rank|score", re.I),
     "**Shortlisting Guidance**\n- Our ML score combines ATS match, skills overlap, and experience\n- Candidates scoring above 75 are strong fits\n- Use the Leaderboard page to compare candidates side by side\n- Enable the Shortlist toggle to track your pipeline"),
    (re.compile(r"bias|fair|diverse", re.I),
     "**Bias-Aware Hiring**\n- Blind screening: hide names/photos in early stages\n- Use structured interviews with a fixed rubric for all candidates\n- Track demographic data to identify funnel drop-off points\n- Focus on skills and demonstrated outcomes, not credentials alone"),
    (re.compile(r"job description|jd|posting", re.I),
     "**Writing Effective Job Descriptions**\n- Lead with impact, not requirements\n- Use inclusive language (avoid gendered terms)\n- List only *must-have* skills; move nice-to-haves to a separate section\n- Include salary range — listings with ranges get 30% more applicants"),
    (re.compile(r"interview|assess|evaluat", re.I),
     "**Interview Best Practices**\n- Define success criteria before interviewing begins\n- Use the same structured questions for all candidates\n- Score each response immediately after the interview\n- Include a diverse interview panel"),
    (re.compile(r"offer|salary|compens", re.I),
     "**Compensation Strategy**\n- Benchmark against industry data (Glassdoor, Levels.fyi, LinkedIn Salary)\n- Build in flexibility for negotiation (~5–10%)\n- Communicate the full package: base, bonus, equity, benefits\n- Move quickly — top candidates typically receive 3+ offers"),
]


def _fallback_response(message: str, persona: str) -> str:
    """Return a rules-based answer when OpenAI is unavailable."""
    bank = _CANDIDATE_FALLBACK if persona == "candidate" else _HR_FALLBACK
    for pattern, response in bank:
        if pattern.search(message):
            return response
    if persona == "candidate":
        return ("I'm here to help with your career journey! 🚀\n\n"
                "I can assist with **resume advice**, **interview preparation**, "
                "**ATS score optimisation**, **skill development**, and **job search strategy**.\n\n"
                "What would you like to work on today?")
    return ("I'm your HR Co-Pilot! 🎯\n\n"
            "I can help with **candidate shortlisting**, **job description writing**, "
            "**interview best practices**, **bias-aware hiring**, and **compensation benchmarks**.\n\n"
            "What's your hiring challenge today?")


# ---------------------------------------------------------------------------
# Context builders
# ---------------------------------------------------------------------------
def build_candidate_context(user, resume=None) -> str:
    """Inject the candidate's resume data into the system prompt."""
    parts = [f"Candidate name: {sanitize_text(user.full_name, max_length=120)}"]
    if resume:
        if resume.parsed_text:
            snippet = redact_secrets(normalize_multiline_text(resume.parsed_text, max_length=1500))
            parts.append(f"\nResume excerpt (first 1500 chars):\n{snippet}")
        if hasattr(resume, "ai_analysis") and resume.ai_analysis:
            ai = resume.ai_analysis
            parts.append(f"\nATS Score: {ai.ats_score}/100")
            if ai.strengths:
                try:
                    strengths = json.loads(ai.strengths)[:3]
                    parts.append(f"Top strengths: {', '.join(strengths)}")
                except Exception:
                    pass
            if ai.missing_skills:
                try:
                    missing = json.loads(ai.missing_skills)[:5]
                    parts.append(f"Missing skills: {', '.join(missing)}")
                except Exception:
                    pass
    return "\n".join(parts)


def build_hr_context(total_candidates: int, shortlisted: int) -> str:
    """Inject platform analytics into the HR system prompt."""
    return (
        f"\nPlatform snapshot:\n"
        f"- Total candidates: {total_candidates}\n"
        f"- Shortlisted: {shortlisted}\n"
    )


# ---------------------------------------------------------------------------
# Core chat function
# ---------------------------------------------------------------------------
def get_chat_response(
    messages_history: list[dict],
    user_message: str,
    persona: str = "candidate",
    context: str = "",
) -> str:
    """
    Generate an AI response using Google Gemini API.

    Args:
        messages_history: List of {'role': ..., 'content': ...} dicts (past turns).
        user_message: The latest user input.
        persona: 'candidate' or 'hr'.
        context: Extra context string injected into the system prompt.

    Returns:
        Assistant reply string.
    """
    user_message = redact_secrets(normalize_multiline_text(user_message, max_length=4000))
    context = redact_secrets(normalize_multiline_text(context, max_length=4000))
    api_key = os.environ.get("GEMINI_API_KEY", "") or os.environ.get("OPENAI_API_KEY", "")

    if not api_key:
        logger.warning("No AI API key set — using fallback chatbot responses.")
        return _fallback_response(user_message, persona)

    # Try Google Gemini first
    gemini_key = os.environ.get("GEMINI_API_KEY", "")
    if gemini_key:
        try:
            import google.generativeai as genai  # lazy import

            genai.configure(api_key=gemini_key)

            system_prompt = PERSONAS.get(persona, _CANDIDATE_SYSTEM)
            if context:
                system_prompt = system_prompt + "\n\n---\n**User Context:**\n" + context

            # Build conversation history for Gemini
            gemini_history = []
            for msg in messages_history[-10:]:
                gemini_role = "user" if msg["role"] == "user" else "model"
                content = redact_secrets(normalize_multiline_text(msg["content"], max_length=1200))
                gemini_history.append({"role": gemini_role, "parts": [content]})

            model = genai.GenerativeModel(
                model_name="gemini-2.5-flash",
                system_instruction=system_prompt,
            )
            chat = model.start_chat(history=gemini_history)
            response = chat.send_message(user_message)
            return response.text.strip()

        except Exception as exc:
            logger.error("Gemini chatbot error: %s", exc)
            return _fallback_response(user_message, persona)

    # Fallback to OpenAI if only that key is set
    openai_key = os.environ.get("OPENAI_API_KEY", "")
    if openai_key:
        try:
            from openai import OpenAI  # lazy import

            client = OpenAI(api_key=openai_key)
            system_prompt = PERSONAS.get(persona, _CANDIDATE_SYSTEM)
            if context:
                system_prompt = system_prompt + "\n\n---\n**User Context:**\n" + context

            openai_messages = [{"role": "system", "content": system_prompt}]
            for msg in messages_history[-10:]:
                openai_messages.append({
                    "role": msg["role"],
                    "content": redact_secrets(normalize_multiline_text(msg["content"], max_length=1200)),
                })
            openai_messages.append({"role": "user", "content": user_message})

            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=openai_messages,
                temperature=0.7,
                max_tokens=800,
            )
            return response.choices[0].message.content.strip()

        except Exception as exc:
            logger.error("OpenAI chatbot error: %s", exc)

    return _fallback_response(user_message, persona)


# ---------------------------------------------------------------------------
# Session helpers
# ---------------------------------------------------------------------------
def create_session(user_id: int, persona: str, title: str | None = None):
    """Create and persist a new ChatSession."""
    from database.db import db
    from database.models import ChatSession

    if persona not in ("candidate", "hr"):
        persona = "candidate"

    if not title:
        ts = datetime.now(timezone.utc).strftime("%b %d %H:%M")
        label = "Career Guide" if persona == "candidate" else "HR Co-Pilot"
        title = f"{label} — {ts}"

    session = ChatSession(user_id=user_id, persona=persona, title=title)
    db.session.add(session)
    db.session.commit()
    return session


def append_message(session_id: int, role: str, content: str):
    """Save a single message turn to the database."""
    from database.db import db
    from database.models import ChatMessage

    msg = ChatMessage(session_id=session_id, role=role, content=content)
    db.session.add(msg)
    db.session.commit()
    return msg


def get_session_history(session_id: int) -> list[dict]:
    """Return all messages in a session as plain dicts for the OpenAI API."""
    from database.models import ChatMessage

    msgs = ChatMessage.query.filter_by(session_id=session_id).order_by(ChatMessage.created_at).all()
    return [{"role": m.role, "content": m.content} for m in msgs]


def delete_session(session_id: int, user_id: int) -> bool:
    """Delete a session only if it belongs to the requesting user."""
    from database.db import db
    from database.models import ChatSession

    session = ChatSession.query.filter_by(id=session_id, user_id=user_id).first()
    if session:
        db.session.delete(session)
        db.session.commit()
        return True
    return False
