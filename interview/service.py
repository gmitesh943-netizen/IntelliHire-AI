"""
OpenAI-based service for generating structured interview questions based on candidate resumes.
Includes fallback mechanisms for offline or unconfigured states.
"""
import json
import logging
from flask import current_app
from openai import OpenAI, APIError

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """
You are a highly experienced Lead Technical Recruiter and Engineering Manager.
Your job is to review a candidate's resume and generate a customized, professional, and targeted set of interview questions for a specific job role and difficulty level.

You MUST respond with a valid JSON object ONLY. Do not write any conversational text before or after the JSON structure.

The JSON schema must be exactly:
{
  "technical_questions": [
    {
      "question": "A technical theory or practical concept question tailored to the candidate's skills and the role.",
      "expected_answer": "A detailed, professional answer that a strong candidate should provide.",
      "hint": "A short hint to guide the candidate if they get stuck.",
      "topic": "The technical topic (e.g., Database Indexing, System Design, REST APIs)."
    }
  ],
  "hr_questions": [
    {
      "question": "A behavioral or situational HR question matching the candidate's background and the difficulty level.",
      "expected_answer": "What a stellar response would emphasize (e.g., STAR method structure, key qualities to show).",
      "evaluation_criteria": "What the interviewer should look for (e.g., leadership, teamwork, adaptability)."
    }
  ],
  "coding_questions": [
    {
      "title": "A short descriptive title of the programming challenge.",
      "problem_statement": "Description of the problem, input formats, output formats, and conditions.",
      "constraints": "Time and space complexity requirements or constraints.",
      "input_output_examples": "Input/Output test cases with explanations.",
      "starter_code": "Boilerplate/Starter function definition in Python, JavaScript, or Java suitable for the candidate's skills.",
      "solution_code": "Complete, correct, clean reference implementation code."
    }
  ],
  "role_specific_questions": [
    {
      "question": "A situational domain-specific scenario question (e.g., debugging a production database lockout, resolving frontend state mismatches).",
      "scenario": "A brief description of the practical production or system scenario.",
      "expected_response": "The ideal sequence of steps or resolution approach expected."
    }
  ]
}

Ensure you generate:
- At least 3 Technical questions.
- At least 2 HR / Behavioral questions.
- At least 1 Coding challenge.
- At least 2 Role-specific scenario questions.

Adapt the questions strictly to the requested Difficulty Level (Beginner, Intermediate, Advanced) and the Candidate's Resume.
"""

USER_PROMPT_TEMPLATE = """
Resume Text:
\"\"\"
{resume_text}
\"\"\"

Target Job Role: {role}
Difficulty Level: {difficulty}

Generate the interview questions based on the candidate's technical skills, experience, and the targeted role/difficulty.
Remember, output valid JSON matching the schema ONLY.
"""

class InterviewGeneratorService:
    """Orchestrates building prompts and generating interview questions via OpenAI API."""

    def __init__(self):
        self._client = None
        self._api_key = None
        self._model = None

    def _init_client(self) -> None:
        """Lazily initialize OpenAI client using current app configuration."""
        if current_app:
            self._api_key = current_app.config.get("OPENAI_API_KEY", "")
            self._model = current_app.config.get("OPENAI_API_MODEL", "gpt-4o-mini")
        else:
            import os
            self._api_key = os.environ.get("OPENAI_API_KEY", "")
            self._model = os.environ.get("OPENAI_API_MODEL", "gpt-4o-mini")

        if not self._api_key:
            raise ValueError("OPENAI_API_KEY is not configured.")

        self._client = OpenAI(api_key=self._api_key)

    def generate_interview(self, resume_text: str, role: str, difficulty: str) -> dict:
        """
        Generate a complete set of interview questions using OpenAI or a local fallback.
        
        Args:
            resume_text: Text content of the candidate's resume
            role: Targeted job role (e.g., "Backend Developer")
            difficulty: "Beginner", "Intermediate", or "Advanced"
            
        Returns:
            Dictionary containing the structured questions.
        """
        try:
            self._init_client()
            user_prompt = USER_PROMPT_TEMPLATE.format(
                resume_text=resume_text or "No resume text available.",
                role=role,
                difficulty=difficulty
            )

            logger.info("Calling OpenAI API to generate interview questions. Role: %s, Diff: %s", role, difficulty)
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.7
            )

            raw_content = response.choices[0].message.content
            parsed_data = json.loads(raw_content)
            return parsed_data

        except Exception as exc:
            logger.warning("OpenAI API call failed or is unconfigured (%s). Using high-quality fallback generator.", exc)
            return self._generate_fallback(resume_text, role, difficulty)

    def _generate_fallback(self, resume_text: str, role: str, difficulty: str) -> dict:
        """Generates realistic role-based mock questions in case OpenAI is unavailable."""
        # Simple extraction of skills to make fallback customized
        skills_detected = []
        possible_skills = ["python", "django", "flask", "fastapi", "react", "next.js", "javascript", "java", "sql", "postgresql", "mysql", "docker", "kubernetes", "git"]
        if resume_text:
            text_lower = resume_text.lower()
            for s in possible_skills:
                if s in text_lower:
                    skills_detected.append(s.capitalize())
        
        if not skills_detected:
            skills_detected = ["Software Engineering", "Problem Solving", "Git", "SQL"]

        # Adapt content to difficulty
        diff_prefix = f"[{difficulty} Level]"
        
        fallback_data = {
            "technical_questions": [
                {
                    "question": f"{diff_prefix} Explain the concept of RESTful API design and status code meanings, specifically focusing on how you would structure endpoints using {skills_detected[0] if skills_detected else 'technologies'}.",
                    "expected_answer": "REST stands for Representational State Transfer. It utilizes HTTP requests to manage data (GET, POST, PUT, DELETE). Key status codes are 200 (OK), 201 (Created), 400 (Bad Request), 401 (Unauthorized), 404 (Not Found), and 500 (Internal Server Error). Endpoints should be plural nouns (e.g., /api/candidates) representing collections.",
                    "hint": "Think about HTTP verbs, status codes, and URI naming conventions.",
                    "topic": "API Design"
                },
                {
                    "question": f"{diff_prefix} What is the difference between SQL and NoSQL databases, and how does your experience with database systems influence your choice between them?",
                    "expected_answer": "SQL databases are relational, table-based, structured, and use SQL for querying. They scale vertically and support ACID properties. NoSQL databases are non-relational, document/key-value/graph-based, dynamic-schema, scale horizontally, and follow the BASE consistency model.",
                    "hint": "Relational vs. Non-relational, schemas, consistency models, and horizontal vs. vertical scaling.",
                    "topic": "Database Systems"
                },
                {
                    "question": f"{diff_prefix} Explain the utility and purpose of Git version control in a team environment. What workflow do you prefer?",
                    "expected_answer": "Git allows multiple developers to work concurrently without overwriting code. Prefers standard workflows like Git Flow or Feature Branching, utilizing Pull Requests (PRs), code reviews, and clean commit logs to merge updates back to the main branch.",
                    "hint": "Focus on conflicts resolution, branching strategies, and collaboration.",
                    "topic": "Version Control"
                }
            ],
            "hr_questions": [
                {
                    "question": f"{diff_prefix} Describe a time when you faced a difficult technical challenge in a project (such as one of those listed on your resume). How did you resolve it?",
                    "expected_answer": "Candidate should use the STAR method: Situation, Task, Action, Result. Highlighting analytical thinking, collaboration, finding root causes, and demonstrating learning outcomes.",
                    "evaluation_criteria": "Problem solving skills, communication clarity, resilience, and STAR method usage."
                },
                {
                    "question": f"{diff_prefix} Why are you interested in the {role} position, and how do your skills in {', '.join(skills_detected[:4])} make you a strong fit?",
                    "expected_answer": "Expression of genuine interest in building robust systems, linking candidate projects directly to required tech stacks, and showing enthusiasm for continuous professional growth.",
                    "evaluation_criteria": "Motivation alignment, skill mapping, enthusiasm, and cultural fit."
                }
            ],
            "coding_questions": [
                {
                    "title": "Reverse Words in a String",
                    "problem_statement": "Given an input string `s`, reverse the order of the words. A word is defined as a sequence of non-space characters. The words in `s` will be separated by at least one space. Return a string of the words in reverse order concatenated by a single space.",
                    "constraints": "Time Complexity: O(N) where N is string length. Space Complexity: O(N) to store output words.",
                    "input_output_examples": "Input: s = \"the sky is blue\"\nOutput: \"blue is sky the\"\n\nInput: s = \"  hello world  \"\nOutput: \"world hello\"",
                    "starter_code": "def reverse_words(s: str) -> str:\n    # Write your code here\n    pass",
                    "solution_code": "def reverse_words(s: str) -> str:\n    return ' '.join(reversed(s.split()))"
                }
            ],
            "role_specific_questions": [
                {
                    "question": f"{diff_prefix} As a {role}, how would you diagnose and fix a sudden slow-down in response times for an endpoint that retrieves candidate records?",
                    "scenario": "A production endpoint serving candidate profiles takes 10+ seconds to load under moderate load.",
                    "expected_response": "1. Analyze logs and APM metrics (latency, DB execution times).\n2. Run EXPLAIN queries on the slow database queries to find missing indexes.\n3. Add indexes to frequently filtered columns (e.g., email, status).\n4. Implement caching (e.g., Redis) for static data.\n5. Optimize ORM lazy loading (prevent N+1 queries by pre-fetching)."
                },
                {
                    "question": f"{diff_prefix} Scenario: A critical security vulnerability is detected in one of the third-party libraries used in your application code. What is your immediate action plan?",
                    "scenario": "A CVE alert indicates a remote code execution vulnerability in a dependency.",
                    "expected_response": "1. Check if the application uses the vulnerable module/function.\n2. Locate the safe version of the dependency and run updates (e.g., pip install --upgrade, npm update).\n3. If no patch exists, disable or isolate the affected feature, or implement a firewall rule/middleware block.\n4. Commit changes, run automated regression tests, and perform hotfix deployment."
                }
            ]
        }

        return fallback_data
