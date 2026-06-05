"""
ml_model/preprocessing.py
--------------------------
Feature engineering for IntelliHire AI ML pipeline.

Two classes are provided:
  • FeatureExtractor  — converts SQLAlchemy ORM objects to a raw feature dict
  • DataPreprocessor  — fits/transforms feature dicts using StandardScaler

The same DataPreprocessor is used at training time (fit_transform) and at
prediction time (transform only), ensuring the exact same scaling is applied.
"""

import os
import pickle
from typing import Optional

import numpy as np

# ── Column order must stay consistent across training & prediction ────────────
FEATURE_COLUMNS = [
    "skills_count",          # Number of detected technical skills
    "experience_years",      # Years of professional experience
    "education_level",       # 0=None 1=Diploma 2=Bachelor 3=Master 4=PhD
    "ats_score",             # ATS compatibility score (0–100)
    "has_certifications",    # 1 if candidate has certifications
    "has_linkedin",          # 1 if LinkedIn URL is present
    "has_github",            # 1 if GitHub URL is present
    "avg_skill_confidence",  # Mean NLP confidence of extracted skills
]

# Education level integer encoding
EDUCATION_MAP = {
    "none": 0,
    "high school": 0,
    "diploma": 1,
    "associate": 1,
    "bachelor": 2,
    "bsc": 2,
    "b.sc": 2,
    "b.tech": 2,
    "b.e": 2,
    "be": 2,
    "btech": 2,
    "master": 3,
    "msc": 3,
    "m.sc": 3,
    "m.tech": 3,
    "mba": 3,
    "mca": 3,
    "phd": 4,
    "doctorate": 4,
    "ph.d": 4,
}

# Path where the fitted scaler is persisted
SCALER_PATH = os.path.join(os.path.dirname(__file__), "scaler.pkl")


# ── Education Parsing Helper ──────────────────────────────────────────────────

def _parse_education_level(education_text: Optional[str]) -> int:
    """
    Convert free-text education field to integer 0–4.

    Matches the highest qualification keyword found in the text.
    Defaults to 0 (none) when text is empty or unrecognised.
    """
    if not education_text:
        return 0

    text = education_text.lower()

    # Check from highest to lowest so 'phd' wins over 'bachelor'
    for keyword, level in sorted(EDUCATION_MAP.items(), key=lambda x: -x[1]):
        if keyword in text:
            return level

    return 0   # Fallback: unknown education


# ── Feature Extractor ─────────────────────────────────────────────────────────

class FeatureExtractor:
    """
    Extract numerical ML features from IntelliHire ORM objects.

    Usage
    -----
    extractor = FeatureExtractor()
    feature_dict = extractor.extract(resume, profile, skills, ai_analysis)
    """

    def extract(
        self,
        resume,           # Resume ORM object
        profile=None,     # CandidateProfile ORM object (may be None)
        skills=None,      # list[Skill] ORM objects (may be None or empty)
        ai_analysis=None, # AIAnalysis ORM object (may be None)
    ) -> dict:
        """
        Build a feature dictionary from all available ORM data sources.
        Falls back to safe zero-values when data is missing (cold start).

        Returns
        -------
        dict  keyed by FEATURE_COLUMNS with float values
        """

        # ── Skills features ───────────────────────────────────────────────
        skill_list = list(skills) if skills else []
        skills_count = len(skill_list)

        # Average NLP confidence across all detected skills
        if skill_list:
            avg_skill_confidence = float(
                np.mean([s.confidence_score or 0.0 for s in skill_list])
            )
        else:
            avg_skill_confidence = 0.0

        # ── Profile features ──────────────────────────────────────────────
        experience_years = 0
        education_level = 0
        has_certifications = 0
        has_linkedin = 0
        has_github = 0

        if profile:
            experience_years = int(profile.experience or 0)
            education_level = _parse_education_level(profile.education)
            has_certifications = 1 if profile.certifications else 0
            has_linkedin = 1 if profile.linkedin else 0
            has_github = 1 if profile.github else 0

        # ── ATS score (from AI Analysis if available) ─────────────────────
        ats_score = 0.0
        if ai_analysis and ai_analysis.ats_score:
            ats_score = float(ai_analysis.ats_score)

        # ── Assemble feature dict ─────────────────────────────────────────
        features = {
            "skills_count": float(skills_count),
            "experience_years": float(experience_years),
            "education_level": float(education_level),
            "ats_score": float(ats_score),
            "has_certifications": float(has_certifications),
            "has_linkedin": float(has_linkedin),
            "has_github": float(has_github),
            "avg_skill_confidence": float(avg_skill_confidence),
        }

        return features

    def dict_to_array(self, feature_dict: dict) -> np.ndarray:
        """
        Convert a feature dict to a 2-D numpy array (1 × n_features)
        in the canonical FEATURE_COLUMNS order.
        """
        vector = [feature_dict.get(col, 0.0) for col in FEATURE_COLUMNS]
        return np.array(vector, dtype=np.float64).reshape(1, -1)


# ── Data Preprocessor (scaler wrapper) ───────────────────────────────────────

class DataPreprocessor:
    """
    Wraps sklearn's StandardScaler with fit/transform methods and
    automatic persistence to disk.

    At training time: call fit_transform(X).
    At prediction time: call transform(X)  (loads saved scaler).
    """

    def __init__(self):
        from sklearn.preprocessing import StandardScaler
        self.scaler = StandardScaler()
        self._fitted = False

    # ── Training-time API ─────────────────────────────────────────────────

    def fit_transform(self, X: np.ndarray) -> np.ndarray:
        """Fit the scaler on training data and return scaled X."""
        X_scaled = self.scaler.fit_transform(X)
        self._fitted = True
        return X_scaled

    def save(self, path: str = SCALER_PATH) -> None:
        """Persist the fitted scaler to disk."""
        with open(path, "wb") as f:
            pickle.dump(self.scaler, f)
        print(f"[preprocessing] Scaler saved -> {path}")

    # ── Prediction-time API ───────────────────────────────────────────────

    def load(self, path: str = SCALER_PATH) -> None:
        """Load a previously fitted scaler from disk."""
        with open(path, "rb") as f:
            self.scaler = pickle.load(f)
        self._fitted = True
        print(f"[preprocessing] Scaler loaded <- {path}")

    def transform(self, X: np.ndarray) -> np.ndarray:
        """Scale X using the previously fitted scaler."""
        if not self._fitted:
            self.load()
        return self.scaler.transform(X)
