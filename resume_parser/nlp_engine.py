"""
spaCy NLP Engine for IntelliHire AI.
Provides tokenization, entity recognition, and pattern matching using spaCy.
Robust fallbacks are built-in to handle missing language models.
"""
import logging
import spacy
from spacy.matcher import PhraseMatcher

logger = logging.getLogger(__name__)

# Core target technologies to detect as requested
TARGET_TECHNOLOGIES = {
    "Python": ["python"],
    "Java": ["java"],
    "SQL": ["sql", "mysql", "postgresql", "sqlite"],
    "Flask": ["flask"],
    "Django": ["django"],
    "React": ["react", "reactjs", "react.js"],
    "Machine Learning": ["machine learning", "ml"],
    "Deep Learning": ["deep learning", "dl", "artificial neural networks", "ann"],
    "AWS": ["aws", "amazon web services", "ec2", "s3"],
    "Docker": ["docker"],
    "Kubernetes": ["kubernetes", "k8s"]
}

class NLPEngine:
    """
    Reusable NLP Engine wrapping spaCy.
    Handles tokenization, customized technology entity extraction, and sentence boundary detection.
    """
    def __init__(self):
        self.nlp = None
        self._init_spacy()
        self._init_matchers()

    def _init_spacy(self):
        """Load spaCy model with safety fallback to a blank English model."""
        try:
            # Load the standard small English model
            self.nlp = spacy.load("en_core_web_sm")
            logger.info("Successfully loaded spaCy 'en_core_web_sm' model.")
        except IOError:
            logger.warning("spaCy 'en_core_web_sm' not found. Falling back to blank 'en' model.")
            try:
                self.nlp = spacy.blank("en")
                # Add sentence segmenter to blank model for sentence boundary parsing
                self.nlp.add_pipe("sentencizer")
            except Exception as exc:
                logger.error("Failed to load blank spaCy model: %s", exc)
                raise exc

    def _init_matchers(self):
        """Initialize Rule-Based Matchers for specific target technologies."""
        if not self.nlp:
            return
        
        # Initialize PhraseMatcher for case-insensitive exact and phrase matching
        self.phrase_matcher = PhraseMatcher(self.nlp.vocab, attr="LOWER")
        
        # Add target technology patterns to the PhraseMatcher
        for tech_name, terms in TARGET_TECHNOLOGIES.items():
            patterns = [self.nlp.make_doc(term) for term in terms]
            self.phrase_matcher.add(tech_name, patterns)

    def process_text(self, text: str) -> spacy.tokens.Doc:
        """
        Process text with spaCy NLP pipeline to return a doc.
        """
        if not self.nlp:
            raise RuntimeError("NLP Engine spaCy model not loaded.")
        return self.nlp(text)

    def extract_entities(self, text: str) -> list[dict]:
        """
        Extract named entities (NER) from text.
        Returns standard spaCy entities (e.g. ORG, PERSON, GPE, PRODUCT) if en_core_web_sm is loaded.
        """
        doc = self.process_text(text)
        entities = []
        for ent in doc.ents:
            entities.append({
                "text": ent.text,
                "label": ent.label_,
                "start": ent.start_char,
                "end": ent.end_char
            })
        return entities

    def extract_matched_technologies(self, text: str) -> list[dict]:
        """
        Scan text using spaCy PhraseMatcher to detect our target technologies.
        
        Returns:
            List of matches, each containing:
            - tech_name: Standardized name of technology (e.g. 'Python')
            - matched_text: Raw text that triggered match (e.g. 'python' or 'ML')
            - sentence: Complete sentence containing match (useful for context checking)
            - index: Character start index in the document
        """
        doc = self.process_text(text)
        matches = self.phrase_matcher(doc)
        
        results = []
        for match_id, start, end in matches:
            tech_name = self.nlp.vocab.strings[match_id]
            span = doc[start:end]
            
            # Retrieve the sentence where the technology is mentioned for contextual scoring
            sentence = span.sent.text if hasattr(span, "sent") and span.sent else ""
            
            results.append({
                "tech_name": tech_name,
                "matched_text": span.text,
                "sentence": sentence,
                "start_char": span.start_char,
                "end_char": span.end_char
            })
            
        return results
