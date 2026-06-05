"""
ATS Score Calculator for IntelliHire AI.
Implements a hybrid scoring algorithm that combines structural heuristics
(section coverage, contact details, word count) with AI-predicted quality scores.
"""
import re

class ATSCalculator:
    """Calculates compatibility and quality scores for candidate resumes."""

    @staticmethod
    def calculate_ats_score(
        resume_text: str,
        profile_data: dict | None,
        ai_predicted_score: int
    ) -> int:
        """
        Calculates a hybrid ATS score (0 to 100).
        
        Formula:
            Final Score = (0.6 * AI_Score) + (0.4 * Heuristic_Score)
            
        Heuristics evaluated (40 points total):
            1. Section Presence (up to 20 points):
               - Experience/Work section: 5 points
               - Education section: 5 points
               - Skills/Tech section: 5 points
               - Professional Summary: 5 points
            2. Contact Completeness (up to 15 points):
               - Email present: 5 points
               - Phone present: 5 points
               - LinkedIn or GitHub link present: 5 points
            3. Text Word Count (up to 5 points):
               - 300 - 1500 words (optimal): 5 points
               - 150 - 299 or 1501 - 2500 words (medium): 3 points
               - Under 150 or over 2500 words: 1 point
        """
        # Ensure text is parsed
        if not resume_text:
            return 0

        heuristic_score = 0
        text_lower = resume_text.lower()

        # 1. Section Coverage (20 pts)
        sections = {
            "experience": [r"experience", r"employment", r"work history", r"professional path"],
            "education": [r"education", r"academic", r"degree", r"university", r"college"],
            "skills": [r"skills", r"technologies", r"technical strengths", r"core competencies"],
            "summary": [r"summary", r"profile", r"objective", r"about me"]
        }
        
        for section, keywords in sections.items():
            for kw in keywords:
                if re.search(rf"\b{kw}\b", text_lower):
                    heuristic_score += 5
                    break  # Found this section, move to next
        
        # 2. Contact Details (15 pts)
        if profile_data:
            if profile_data.get("email"):
                heuristic_score += 5
            if profile_data.get("phone"):
                heuristic_score += 5
            if profile_data.get("linkedin") or profile_data.get("github"):
                heuristic_score += 5
        else:
            # Fallback regex checks in text
            if "@" in text_lower:
                heuristic_score += 5
            if re.search(r"\d{3}[-.\s]?\d{3}[-.\s]?\d{4}", text_lower) or "+" in text_lower:
                heuristic_score += 5
            if "linkedin.com" in text_lower or "github.com" in text_lower:
                heuristic_score += 5

        # 3. Word Count (5 pts)
        words = len(resume_text.split())
        if 300 <= words <= 1500:
            heuristic_score += 5
        elif 150 <= words < 300 or 1500 < words <= 2500:
            heuristic_score += 3
        else:
            heuristic_score += 1

        # Normalized heuristic score (out of 100)
        # Max points possible = 20 (sections) + 15 (contacts) + 5 (word count) = 40.
        # Multiply by 2.5 to map 40 points to a 100-point scale.
        normalized_heuristic = min(100, int(heuristic_score * 2.5))

        # Clamp AI score to range [0, 100]
        clamped_ai_score = max(0, min(100, ai_predicted_score))

        # Hybrid weight calculation
        final_score = int((0.6 * clamped_ai_score) + (0.4 * normalized_heuristic))
        
        # Return final score bounded by 0-100
        return max(0, min(100, final_score))
