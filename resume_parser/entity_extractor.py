"""
spaCy Entity Extractor for IntelliHire AI.
Uses Named Entity Recognition (NER) to isolate candidate names and education details.
"""
import logging
import re
import spacy

logger = logging.getLogger(__name__)

# List of common academic degrees
ACADEMIC_DEGREES = [
    "bachelor", "b.tech", "m.tech", "b.sc", "m.sc", "b.e", "m.e", "mba", "mca",
    "ph.d", "phd", "b.a", "m.a", "b.com", "m.com", "associate degree",
    "b.s", "m.s", "bs", "ms"
]

class EntityExtractor:
    """
    NLP Entity Extractor wrapping spaCy for custom resume entity isolation.
    Extracts name (PERSON) and constructs structured education outlines.
    """
    def __init__(self):
        self.nlp = None
        self._init_spacy()

    def _init_spacy(self):
        """Load spaCy English model with fallback support."""
        try:
            self.nlp = spacy.load("en_core_web_sm")
        except IOError:
            logger.warning("spaCy 'en_core_web_sm' not found in EntityExtractor. Loading blank English model.")
            try:
                self.nlp = spacy.blank("en")
            except Exception as exc:
                logger.error("Failed to load blank spaCy model: %s", exc)
                raise exc

    def extract_name(self, text: str) -> tuple[str | None, float]:
        """
        Extract candidate name from resume text.

        Strategy:
        0. Pre-process: if the first line contains " - " or " | ", split before it
           (handles "Jane Smith - Senior Engineer" → extract "Jane Smith").
        1. First line check: if 2-4 capitalized alpha words with no contact noise → name.
        2. spaCy PERSON entity scan on the first 6 header lines.
        3. Fallback: find first 2-3 capitalized words in any header line.
        """
        if not text:
            return None, 0.0

        lines = [line.strip() for line in text.splitlines() if line.strip()][:6]
        if not lines:
            return None, 0.0

        # Strategy 0: Handle "Name - Title" or "Name | Title" header format
        first_line = lines[0]
        pre_separator = re.split(r"\s[\-|]\s", first_line, maxsplit=1)[0].strip()
        candidate_words = [w for w in pre_separator.split() if w.isalpha()]
        exclude_keywords = {"resume", "curriculum", "vitae", "summary", "contact", "profile", "page"}

        if 2 <= len(candidate_words) <= 4 and all(w[0].isupper() for w in candidate_words):
            if not any(w.lower() in exclude_keywords for w in candidate_words):
                return " ".join(candidate_words), 0.95

        # Strategy 1: Full first line check (2-4 alpha words, all Title-case)
        words = [w for w in first_line.split() if w.isalpha()]
        if 2 <= len(words) <= 4 and all(w[0].isupper() for w in words):
            if not any(w.lower() in exclude_keywords for w in words):
                clean_name = re.sub(r"[^\w\s]", "", first_line).strip()
                return clean_name, 0.90

        # Strategy 2: spaCy PERSON entities in header
        header_text = "\n".join(lines)
        doc = self.nlp(header_text)

        person_entities = []
        for ent in doc.ents:
            if ent.label_ == "PERSON":
                name_candidate = ent.text.strip().replace("\n", " ")
                name_candidate = re.sub(r"[^\w\s]", "", name_candidate).strip()
                ent_words = name_candidate.split()
                if 2 <= len(ent_words) <= 4:
                    if not any(w.lower() in exclude_keywords for w in ent_words):
                        person_entities.append((ent, name_candidate))

        if person_entities:
            first_ent, name = person_entities[0]
            confidence = 0.75
            if first_ent.start_char < len(header_text) * 0.4:
                confidence += 0.15
            if name.istitle():
                confidence += 0.09
            return name, round(min(confidence, 0.99), 2)

        # Strategy 3: Fallback — any line with 2-3 capitalized words
        for line in lines[:4]:
            alpha_words = [w for w in line.split() if w.isalpha()]
            if 2 <= len(alpha_words) <= 3 and all(w[0].isupper() for w in alpha_words):
                if "@" not in line and not any(
                    k in line.lower() for k in ("resume", "page", "phone", "email")
                ):
                    return " ".join(alpha_words), 0.55

        return None, 0.0

    def extract_education(self, text: str) -> tuple[str | None, float]:
        """
        Extract academic degrees and school names per line (which is extremely robust for bulleted layouts).
        """
        if not text:
            return None, 0.0
            
        education_records = []
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        
        # Sort degrees by length descending to match full names first (e.g. associate degree before b.a)
        sorted_degrees = sorted(ACADEMIC_DEGREES, key=len, reverse=True)
        edu_keywords = {"university", "college", "school", "institute", "academy", "polytechnic"}
        
        for line in lines:
            line_lower = line.lower()
            
            # Check for educational keywords or institutions
            matched_inst = None
            for kw in edu_keywords:
                if kw in line_lower:
                    # Capture the name of the institution (e.g. from start of line or around keyword)
                    inst_match = re.search(r"\b([^,\.\-\n]*" + re.escape(kw) + r"[^,\.\-\n]*)\b", line_lower)
                    if inst_match:
                        matched_inst = inst_match.group(1).strip().title()
                        break
            
            # Check for academic degree
            matched_degree = None
            for degree in sorted_degrees:
                # Match degree as a word boundary
                if re.search(rf"\b{re.escape(degree)}\b", line_lower):
                    matched_degree = degree.upper()
                    break
                    
            if matched_degree or matched_inst:
                if matched_degree and matched_inst:
                    record = f"{matched_degree} at {matched_inst}"
                elif matched_degree:
                    # Capture degree + major details in this line
                    match_span = re.search(rf"\b{re.escape(matched_degree.lower())}\b[^,\n\.]*", line_lower)
                    record = match_span.group(0).title() if match_span else matched_degree
                else:
                    record = matched_inst
                    
                education_records.append(record.strip())
                
        if education_records:
            # Deduplicate and clean
            unique_records = []
            for r in education_records:
                # Capitalize acronyms correctly (e.g. "M.s." to "M.S.", "B.e." to "B.E.")
                for deg in sorted_degrees:
                    if deg.title() in r:
                        r = r.replace(deg.title(), deg.upper())
                
                if r not in unique_records:
                    if not any(r in existing or existing in r for existing in unique_records):
                        unique_records.append(r)
            
            summary = ", ".join(unique_records[:3])
            confidence = 0.70
            if any(" at " in r for r in unique_records):
                confidence += 0.15
            if len(unique_records) > 1:
                confidence += 0.10
                
            return summary, round(min(confidence, 0.99), 2)
            
        return None, 0.0
