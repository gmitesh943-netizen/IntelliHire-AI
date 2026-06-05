"""
skill_gap/service.py
Core analysis engine for comparing resumes and job postings.
Computes matched/missing skills, recommends learning paths,
suggests target technologies, generates a career roadmap,
and persists analysis in the database.
"""
import json
import logging
import os
from datetime import datetime, timezone

from database.db import db
from database.models import Job, Resume, Skill, SkillGapAnalysis

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Skill Database for Fallback Recommendations
# ---------------------------------------------------------------------------
_SKILL_CATALOG = {
    "python": {
        "courses": [
            {"title": "Python for Everybody Specialization", "platform": "Coursera", "url": "https://www.coursera.org/specializations/python"},
            {"title": "Complete Python Bootcamp from Zero to Hero", "platform": "Udemy", "url": "https://www.udemy.com/course/complete-python-bootcamp/"}
        ],
        "project": "Build a functional REST API using FastAPI with full automated unit tests (Pytest).",
        "techs": ["FastAPI", "Django", "Pytest", "Poetry", "Pydantic"]
    },
    "javascript": {
        "courses": [
            {"title": "The Complete JavaScript Course 2026: Build Real Projects", "platform": "Udemy", "url": "https://www.udemy.com/course/the-complete-javascript-course-for-beginners/"},
            {"title": "JavaScript Algorithms and Data Structures", "platform": "freeCodeCamp", "url": "https://www.freecodecamp.org/learn/javascript-algorithms-and-data-structures-v8/"}
        ],
        "project": "Create a rich web application dashboard with interactive graphs drawing from public REST APIs.",
        "techs": ["ES6+", "Node.js", "Vite", "Webpack", "JSON"]
    },
    "react": {
        "courses": [
            {"title": "React - The Complete Guide (incl. Next.js, Redux)", "platform": "Udemy", "url": "https://www.udemy.com/course/react-the-complete-guide-incl-redux/"},
            {"title": "Learn React", "platform": "Scrimba", "url": "https://scrimba.com/learn/learnreact"}
        ],
        "project": "Develop a Kanban task board utilizing Redux Toolkit state management and drag-and-drop mechanics.",
        "techs": ["Redux Toolkit", "Next.js", "React Router", "Tailwind CSS"]
    },
    "sql": {
        "courses": [
            {"title": "The Ultimate MySQL Bootcamp: Go from SQL Beginner to Expert", "platform": "Udemy", "url": "https://www.udemy.com/course/the-ultimate-mysql-bootcamp-go-from-sql-beginner-to-expert/"},
            {"title": "SQL for Data Science", "platform": "Coursera", "url": "https://www.coursera.org/learn/sql-for-data-science"}
        ],
        "project": "Design a relational database schema for an e-commerce backend, seed it, and write advanced JOIN query metrics.",
        "techs": ["PostgreSQL", "SQLAlchemy", "Alembic", "Redis"]
    },
    "flask": {
        "courses": [
            {"title": "REST APIs with Flask and Python", "platform": "Udemy", "url": "https://www.udemy.com/course/rest-apis-with-flask-and-python/"},
            {"title": "Flask Web Development Course", "platform": "FreeCodeCamp", "url": "https://www.youtube.com/watch?v=dam0G9t16uU"}
        ],
        "project": "Create a multi-user blog application with complete user auth sessions, SQLite database integration, and blueprints.",
        "techs": ["Flask-SQLAlchemy", "Flask-Migrate", "Flask-WTF", "Flask-Login"]
    },
    "docker": {
        "courses": [
            {"title": "Docker and Kubernetes: The Complete Guide", "platform": "Udemy", "url": "https://www.udemy.com/course/docker-and-kubernetes-the-complete-guide/"},
            {"title": "Docker for Beginners", "platform": "Docker", "url": "https://docker-curriculum.com/"}
        ],
        "project": "Containerize a Flask application and a MySQL server using Docker Compose, establishing shared network volumes.",
        "techs": ["Docker Compose", "Multi-stage builds", "Nginx", "Kubernetes"]
    },
    "git": {
        "courses": [
            {"title": "Version Control with Git", "platform": "Coursera", "url": "https://www.coursera.org/learn/version-control-with-git"},
            {"title": "Git & GitHub Complete Practical Course", "platform": "Udemy", "url": "https://www.udemy.com/course/git-and-github-complete-course/"}
        ],
        "project": "Establish a GitHub repository with branching workflows, a pull request process, and a simple CI/CD action script.",
        "techs": ["GitHub Actions", "Git Flow", "Markdown", "Conventional Commits"]
    },
    "html": {
        "courses": [
            {"title": "Build Responsive Real-World Websites with HTML and CSS", "platform": "Udemy", "url": "https://www.udemy.com/course/design-and-develop-a-killer-website-with-html5-and-css3/"}
        ],
        "project": "Create a semantic, responsive company landing page using modern layout systems (CSS Grid and Flexbox).",
        "techs": ["HTML5", "CSS Grid", "Flexbox", "BEM Methodology"]
    },
    "css": {
        "courses": [
            {"title": "CSS - The Complete Guide 2026 (Flexbox, Grid, Sass)", "platform": "Udemy", "url": "https://www.udemy.com/course/css-the-complete-guide-incl-flexbox-grid-sass/"}
        ],
        "project": "Build a responsive CSS dashboard interface complete with theme toggling (dark/light) using custom variables.",
        "techs": ["CSS Variables", "Sass / SCSS", "Tailwind CSS", "Bootstrap"]
    },
    "machine learning": {
        "courses": [
            {"title": "Machine Learning Specialization by Andrew Ng", "platform": "Coursera", "url": "https://www.coursera.org/specializations/machine-learning-introduction"},
            {"title": "Applied Machine Learning Course", "platform": "Scikit-Learn", "url": "https://scikit-learn.org/stable/tutorial/index.html"}
        ],
        "project": "Train a multi-class text classifier, evaluate it using a confusion matrix, and package it behind a FastAPI endpoint.",
        "techs": ["Scikit-Learn", "Pandas", "NumPy", "Jupyter Notebooks", "Joblib"]
    }
}

def _normalize_skill(skill_name: str) -> str:
    """Lowercase and clean skill name for matching."""
    return skill_name.strip().lower()

def _get_fallback_analysis(matched: list[str], missing: list[str], job_title: str) -> dict:
    """Generate a highly detailed rules-based analysis when LLM APIs are unavailable."""
    # 1. Suggested Technologies
    suggested_techs = set()
    for m in missing:
        norm = _normalize_skill(m)
        if norm in _SKILL_CATALOG:
            suggested_techs.update(_SKILL_CATALOG[norm]["techs"])
        else:
            # Smart defaults depending on the keyword
            if any(k in norm for k in ["data", "model", "analytics"]):
                suggested_techs.update(["Pandas", "Scikit-Learn", "Jupyter"])
            elif any(k in norm for k in ["web", "front", "ui", "app"]):
                suggested_techs.update(["React", "Tailwind CSS", "Vite"])
            elif any(k in norm for k in ["back", "api", "server"]):
                suggested_techs.update(["FastAPI", "PostgreSQL", "Docker"])
            else:
                suggested_techs.add(m.capitalize())

    tech_list = list(suggested_techs)[:8]
    if not tech_list:
        tech_list = ["Git", "Docker", "REST APIs", "Modern Development Frameworks"]

    # 2. Learning Path (Markdown)
    path_parts = ["### Recommended Learning Path\n\nTo bridge the gap and qualify for this role, we recommend working through these resources and projects:\n"]
    
    for i, m in enumerate(missing, 1):
        norm = _normalize_skill(m)
        path_parts.append(f"#### Step {i}: Master **{m.capitalize()}**")
        if norm in _SKILL_CATALOG:
            catalog = _SKILL_CATALOG[norm]
            path_parts.append("**Recommended Courses / Resources:**")
            for course in catalog["courses"]:
                path_parts.append(f"- [{course['title']} ({course['platform']})]({course['url']})")
            path_parts.append(f"**Hands-on Project:**\n* {catalog['project']}")
        else:
            # Generic recommendations
            path_parts.append("**Recommended Courses / Resources:**")
            path_parts.append(f"- Search for highly rated courses on **Coursera** or **Udemy** covering *{m.capitalize()}* basics.")
            path_parts.append(f"- Review official documentation and open-source GitHub project configurations for *{m.capitalize()}*.")
            path_parts.append(f"**Hands-on Project:**\n* Build a custom project utilizing *{m.capitalize()}* to solve a practical problem (e.g. CLI tool, web dashboard, or service component).")
        path_parts.append("")

    learning_path_md = "\n".join(path_parts)

    # 3. Career Roadmap (Markdown)
    roadmap_parts = [
        f"### {job_title} Preparation Roadmap\n",
        "#### 🏁 Phase 1: Core Fundamentals (Weeks 1 - 4)",
        "Focus heavily on building foundation knowledge in missing skills. Allocate 10-15 hours per week.",
        f"- **Primary Focus**: Learn the syntax, principles, and workflows of: *{', '.join(missing[:3])}*.",
        "- **Milestone**: Complete introductory courses and build simple command-line or interface prototypes.",
        "",
        "#### 🛠️ Phase 2: Portfolio Construction (Weeks 5 - 8)",
        "Establish proof of capability. Put learning into practice by creating public Github repositories.",
        f"- **Primary Focus**: Build the recommended hands-on projects combining your existing skills with: *{', '.join(tech_list[:3])}*.",
        "- **Milestone**: Publish 2 functional portfolio repositories complete with clean README files and unit tests.",
        "",
        "#### 🚀 Phase 3: Resume Review & Interview Prep (Weeks 9 - 12)",
        "Optimize your profile for ATS matching systems and practice behavior and system design responses.",
        f"- **Primary Focus**: Integrate the newly acquired skills and projects into your resume.",
        "- **Milestone**: Practice mock interview questions relating to these technologies and start applying to similar openings."
    ]
    career_roadmap_md = "\n".join(roadmap_parts)

    return {
        "matching_skills": matched,
        "missing_skills": missing,
        "learning_path": learning_path_md,
        "suggested_technologies": tech_list,
        "career_roadmap": career_roadmap_md
    }

def _get_ai_analysis(
    resume_skills: list[str],
    job_skills: list[str],
    job_title: str,
    job_description: str,
    matched: list[str],
    missing: list[str],
) -> dict | None:
    """Attempt to generate analysis using Gemini or OpenAI."""
    gemini_key = os.environ.get("GEMINI_API_KEY")
    openai_key = os.environ.get("OPENAI_API_KEY")

    if not gemini_key and not openai_key:
        logger.info("No AI API keys configured for Skill Gap Analysis — using rules fallback.")
        return None

    # Construct the instruction and data payload
    prompt = f"""
Perform a professional Skill Gap Analysis.
You are comparing a candidate's resume against a Job Posting.

DATA:
- Job Title: {job_title}
- Job Description: {job_description}
- Required Job Skills: {', '.join(job_skills)}
- Candidate's Extracted Skills: {', '.join(resume_skills)}
- Pre-matched Skills: {', '.join(matched)}
- Missing Skills Detected: {', '.join(missing)}

You must return your response strictly as a JSON object with the following structure. Do not output any markdown wrapper outside of the JSON payload. Ensure keys are exactly:
{{
  "learning_path": "Markdown formatting detailing step-by-step guides with 1-2 online course recommendations (naming sites like Coursera, Udemy, MDN) and 1 practical hands-on project the candidate can build for EACH missing skill.",
  "suggested_technologies": ["A list of 5-8 modern libraries, tools, database engines, or frameworks the candidate should learn next corresponding to these missing skills"],
  "career_roadmap": "Markdown detailing a structured 3-phase roadmap (Phase 1: Core Fundamentals, Phase 2: Portfolio Construction, Phase 3: Profile Optimization) showing how the candidate can bridge the gap over a 12-week period."
}}
"""

    # 1. Try Google Gemini first
    if gemini_key:
        try:
            import google.generativeai as genai
            genai.configure(api_key=gemini_key)
            model = genai.GenerativeModel("gemini-2.5-flash")
            response = model.generate_content(prompt)
            text = response.text.strip()
            
            # Clean JSON code block wrappers if generated
            if text.startswith("```json"):
                text = text[7:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
            
            data = json.loads(text)
            # Basic validation of keys
            if "learning_path" in data and "suggested_technologies" in data and "career_roadmap" in data:
                return data
            logger.warning("Gemini JSON was missing expected keys.")
        except Exception as exc:
            logger.error("Gemini failed in skill gap analyzer: %s", exc)

    # 2. Try OpenAI fallback
    if openai_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=openai_key)
            completion = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a specialized career counselor. You output valid JSON payloads."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2,
                response_format={"type": "json_object"}
            )
            raw = completion.choices[0].message.content.strip()
            data = json.loads(raw)
            if "learning_path" in data and "suggested_technologies" in data and "career_roadmap" in data:
                return data
            logger.warning("OpenAI JSON was missing expected keys.")
        except Exception as exc:
            logger.error("OpenAI failed in skill gap analyzer: %s", exc)

    return None

def generate_skill_gap_analysis(resume_id: int, job_id: int, force: bool = False) -> SkillGapAnalysis:
    """
    Compare resume skills with job skills, identify gaps, recommend paths,
    and persist results.
    """
    # 1. Check for existing analysis to prevent repetitive API calls
    if not force:
        existing = SkillGapAnalysis.query.filter_by(resume_id=resume_id, job_id=job_id).first()
        if existing:
            logger.info("Found cached SkillGapAnalysis for resume %d and job %d", resume_id, job_id)
            return existing

    # 2. Load Resume and Job
    resume = Resume.query.get_or_404(resume_id)
    job = Job.query.get_or_404(job_id)

    # 3. Retrieve Resume Skills (from extracted skills table)
    db_skills = resume.skills.all()
    resume_skills = [s.skill_name for s in db_skills]
    
    # Simple fallback: if database skills are empty, inspect parsed text for required job skills
    if not resume_skills and resume.parsed_text:
        text_lower = resume.parsed_text.lower()
        # Find matches from job required skills
        job_req = job.skills_list()
        resume_skills = [s for s in job_req if s.lower() in text_lower]

    job_skills = job.skills_list()

    # 4. Compare Skills (case-insensitive set matching)
    normalized_resume = {_normalize_skill(s) for s in resume_skills}
    
    matched = []
    missing = []
    
    for js in job_skills:
        norm_js = _normalize_skill(js)
        # Check if the job skill exists in normalized resume skills
        if norm_js in normalized_resume:
            matched.append(js)
        else:
            # Double check substring matching for multi-word skills
            matched_sub = False
            for rs in normalized_resume:
                if rs in norm_js or norm_js in rs:
                    matched_sub = True
                    break
            if matched_sub:
                matched.append(js)
            else:
                missing.append(js)

    # 5. Get recommendations (AI or fallback)
    analysis_data = _get_ai_analysis(
        resume_skills=resume_skills,
        job_skills=job_skills,
        job_title=job.title,
        job_description=job.description,
        matched=matched,
        missing=missing
    )

    if not analysis_data:
        # Fall back to high quality rules based roadmap
        analysis_data = _get_fallback_analysis(matched, missing, job.title)

    # 6. Save or update record in database
    analysis = SkillGapAnalysis.query.filter_by(resume_id=resume_id, job_id=job_id).first()
    if not analysis:
        analysis = SkillGapAnalysis(
            resume_id=resume_id,
            job_id=job_id
        )
        db.session.add(analysis)

    # Assign values
    analysis.matching_skills = json.dumps(analysis_data.get("matching_skills", matched))
    analysis.missing_skills = json.dumps(analysis_data.get("missing_skills", missing))
    analysis.learning_path = analysis_data.get("learning_path", "")
    analysis.suggested_technologies = json.dumps(analysis_data.get("suggested_technologies", []))
    analysis.career_roadmap = analysis_data.get("career_roadmap", "")
    analysis.updated_at = datetime.now(timezone.utc)

    db.session.commit()
    logger.info("Successfully saved SkillGapAnalysis id=%d for resume %d and job %d", analysis.id, resume_id, job_id)

    return analysis
