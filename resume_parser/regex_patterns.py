"""
Regex patterns and utilities for candidate information extraction.
Provides compiled regular expressions to extract emails, phone numbers,
LinkedIn links, GitHub links, certifications, and years of experience.
"""
import re

# Email: standard RFC 5322 compliance pattern
EMAIL_PATTERN = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,10}\b",
    re.IGNORECASE
)

# Phone Number: multi-branch regex covering global and shorthand formats
PHONE_PATTERN = re.compile(
    r"\+?\d{1,3}[-.\s]?\(?\d{3}\)?[-.\s]?\d{3,4}[-.\s]?\d{3,4}"   # +1-555-555-0199 / +1 (555) 555-1234
    r"|\+?\d{1,3}[-.\s]?\(?\d{3}\)?[-.\s]?\d{4}"                   # +1-555-0199
    r"|\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}"                         # (555) 555-1234 / 555-555-1234
    r"|\+?\d{1,4}[-.\s]?\d{2,4}[-.\s]?\d{3,4}[-.\s]?\d{3,4}"       # +91 98765 43210
)

# LinkedIn Profile: matches common linkedin.com/in/username formats
LINKEDIN_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.)?linkedin\.com/in/([A-Za-z0-9_-]+)/?\b",
    re.IGNORECASE
)

# GitHub Profile: matches common github.com/username formats
GITHUB_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_-]+)/?\b",
    re.IGNORECASE
)

# Years of Experience: matches expressions stating length of experience
EXPERIENCE_PATTERNS = [
    re.compile(r"(\d{1,2})\+?\s*(?:years?|yrs?)(?:\s+of)?\s+(?:experience|work|industry|exp)\b", re.IGNORECASE),
    re.compile(r"(?:experience|history|exp)\s*:\s*(\d{1,2})\+?\s*(?:years?|yrs?)\b", re.IGNORECASE),
    re.compile(r"\b(\d{1,2})\+?\s*(?:years?|yrs?)\s+developing\b", re.IGNORECASE)
]

# Certifications: comprehensive scanner for standard industry certifications
CERTIFICATION_KEYWORDS = [
    "AWS Certified", "AWS Cloud Practitioner", "AWS Solutions Architect", "AWS Developer",
    "PMP", "Project Management Professional",
    "Certified ScrumMaster", "CSM", "Certified Scrum Master", "Scrum Master",
    "Google Cloud Certified", "GCP Certified", "Professional Cloud Architect",
    "Microsoft Certified", "Azure Fundamentals", "Azure Administrator", "MCSE",
    "CCNA", "CCNP", "Cisco Certified",
    "CompTIA Security+", "CompTIA A+", "CompTIA Network+",
    "CISSP", "Certified Information Systems Security Professional",
    "ITIL", "ITIL Foundation",
    "Salesforce Certified", "Certified Kubernetes Administrator", "CKA"
]

def find_email(text: str) -> str | None:
    """Scan text for the first matching email address."""
    match = EMAIL_PATTERN.search(text)
    return match.group(0) if match else None

def find_phone(text: str) -> str | None:
    """Scan text for the first matching phone number."""
    match = PHONE_PATTERN.search(text)
    return match.group(0) if match else None

def find_linkedin(text: str) -> str | None:
    """Scan text for a LinkedIn profile URL."""
    match = LINKEDIN_PATTERN.search(text)
    if match:
        # Reconstruct standard clean URL
        return f"https://linkedin.com/in/{match.group(1)}"
    return None

def find_github(text: str) -> str | None:
    """Scan text for a GitHub profile URL."""
    match = GITHUB_PATTERN.search(text)
    if match:
        # Reconstruct standard clean URL
        return f"https://github.com/{match.group(1)}"
    return None

def find_experience_years(text: str) -> int:
    """
    Scan text using experience patterns to extract maximum declared years of experience.
    Returns 0 if not found.
    """
    years = []
    for pattern in EXPERIENCE_PATTERNS:
        matches = pattern.findall(text)
        for m in matches:
            try:
                years.append(int(m))
            except ValueError:
                continue
    return max(years) if years else 0

def find_certifications(text: str) -> list[str]:
    """
    Search text for a comprehensive set of industry certifications.
    Returns list of matched certifications.
    """
    found = []
    text_lower = text.lower()
    for cert in CERTIFICATION_KEYWORDS:
        # Match word boundaries for abbreviations, case-insensitive substring for phrases
        if len(cert) <= 4:
            pattern = rf"\b{re.escape(cert.lower())}\b"
            if re.search(pattern, text_lower):
                found.append(cert)
        else:
            if cert.lower() in text_lower:
                found.append(cert)
    return list(set(found))
