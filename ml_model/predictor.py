import os
import pickle
import logging
from typing import Dict
import numpy as np

from database.models import Resume
from ml_model.preprocessing import FeatureExtractor, DataPreprocessor
from ml_model.ensemble import EnsembleClassifier

logger = logging.getLogger(__name__)

# Paths for persisted model and scaler
_BASE_DIR = os.path.dirname(__file__)
_MODEL_PATH = os.path.join(_BASE_DIR, "model.pkl")
_SCALER_PATH = os.path.join(_BASE_DIR, "scaler.pkl")

# Default classification categories
_ROLES = [
    "Data Scientist",
    "Backend Developer",
    "Frontend Developer",
    "Full Stack Developer",
    "AI Engineer",
    "DevOps Engineer",
]

class MLPredictor:
    """Encapsulates predictive hiring score model and role classification logic.

    Uses EnsembleClassifier (Logistic Regression + Random Forest) trained on engineered
    numerical features (skills count, experience, education, etc.) to calculate the
    hiring probability, and applies text keyword-matching for job role classification.
    """

    def __init__(self) -> None:
        self.model = self._load_model()
        self.scaler = self._load_scaler()
        self.extractor = FeatureExtractor()

    def _load_model(self):
        """Load the EnsembleClassifier model.pkl if it exists."""
        if os.path.exists(_MODEL_PATH):
            try:
                with open(_MODEL_PATH, "rb") as f:
                    model = pickle.load(f)
                logger.info("Loaded EnsembleClassifier from model.pkl")
                return model
            except Exception as e:
                logger.error("Failed to load model.pkl: %s", e)
        # Lightweight dummy model fallback if model.pkl is missing
        logger.warning("model.pkl not found or failed to load. Creating fallback EnsembleClassifier.")
        model = EnsembleClassifier()
        # Train on mock data to fit scaler and model weights
        X_mock = np.random.rand(10, 8)
        y_mock = np.random.randint(0, 2, 10)
        model.fit(X_mock, y_mock)
        return model

    def _load_scaler(self) -> DataPreprocessor:
        """Load the DataPreprocessor/StandardScaler from scaler.pkl if it exists."""
        preprocessor = DataPreprocessor()
        if os.path.exists(_SCALER_PATH):
            try:
                preprocessor.load(_SCALER_PATH)
                logger.info("Loaded StandardScaler from scaler.pkl")
            except Exception as e:
                logger.error("Failed to load scaler.pkl: %s", e)
        else:
            logger.warning("scaler.pkl not found. Initializing empty DataPreprocessor.")
            # Initialize with fitting on dummy data to prevent scaling crash
            X_mock = np.random.rand(10, 8)
            preprocessor.fit_transform(X_mock)
        return preprocessor

    def _classify_role_by_keywords(self, text: str) -> tuple[str, float]:
        """Classify the candidate's role based on resume text keyword occurrences."""
        if not text:
            return "Full Stack Developer", 50.0
        
        text_lower = text.lower()
        
        keywords = {
            "AI Engineer": [
                "deep learning", "machine learning", "neural networks", "pytorch",
                "tensorflow", "artificial intelligence", "nlp", "computer vision",
                "transformers", "large language models", "llm", "keras"
            ],
            "Data Scientist": [
                "data science", "pandas", "numpy", "scikit-learn", "data analysis",
                "statistics", "matplotlib", "seaborn", "tableau", "data visualization",
                "regression", "clustering", "r programming", "data analyst"
            ],
            "DevOps Engineer": [
                "docker", "kubernetes", "aws", "devops", "ci/cd", "jenkins",
                "terraform", "ansible", "azure", "gcp", "cloud computing",
                "linux administration", "nginx", "bash scripting"
            ],
            "Frontend Developer": [
                "react", "angular", "vue", "html", "css", "javascript",
                "typescript", "frontend", "ui/ux", "sass", "bootstrap",
                "jquery", "tailwind"
            ],
            "Backend Developer": [
                "django", "flask", "spring boot", "rest api", "sql", "postgresql",
                "mysql", "backend", "node.js", "express.js", "java", "python",
                "mongodb", "redis", "fastapi", "microservices"
            ],
            "Full Stack Developer": [
                "full stack", "fullstack", "mern", "mean", "jamstack"
            ]
        }
        
        scores = {}
        for role, words in keywords.items():
            score = 0
            for word in words:
                score += text_lower.count(word)
            scores[role] = score
            
        max_role = max(scores, key=scores.get)
        max_score = scores[max_role]
        
        if max_score == 0:
            return "Full Stack Developer", 50.0
            
        total_matched = sum(scores.values())
        confidence = (max_score / total_matched) * 100.0 if total_matched > 0 else 50.0
        confidence = min(max(confidence, 55.0), 95.0)
        
        return max_role, round(confidence, 1)

    def predict(self, resume_id: int) -> Dict:
        """Predict the job role and return hiring score details.

        Extracts features, normalizes, runs EnsembleClassifier prediction, and
        performs keyword-based role classification.
        """
        resume = Resume.query.get(resume_id)
        if not resume:
            return {
                "predicted_role": None,
                "role_confidence": 0.0,
                "ml_score": 0.0,
                "hiring_probability": 0.0,
                "confidence_score": 0.0,
                "verdict": "Reject",
                "confidence_label": "Low",
                "confidence_class": "danger",
                "verdict_class": "danger",
                "feature_breakdown": {}
            }

        # 1. Feature Engineering
        profile = resume.profile
        skills = resume.skills.all()
        ai_analysis = resume.ai_analysis

        feature_dict = self.extractor.extract(resume, profile, skills, ai_analysis)
        X = self.extractor.dict_to_array(feature_dict)

        # 2. Scaling and ML Model Inference
        X_scaled = self.scaler.transform(X)
        proba = self.model.predict_proba(X_scaled)[0]  # shape (2,)

        hiring_probability = float(proba[1]) * 100.0
        hiring_probability = round(hiring_probability, 1)
        ml_score = hiring_probability

        # Difference between classes as confidence metric
        confidence_val = abs(proba[1] - proba[0]) * 100.0
        confidence_val = round(confidence_val, 1)

        verdict = (
            "Strong Hire" if hiring_probability >= 80 else
            "Possible Hire" if hiring_probability >= 60 else
            "Reject"
        )
        verdict_class = (
            "success" if verdict == "Strong Hire" else
            "warning" if verdict == "Possible Hire" else
            "danger"
        )

        confidence_label = "High" if confidence_val >= 40 else ("Medium" if confidence_val >= 20 else "Low")
        confidence_class = "success" if confidence_label == "High" else ("warning" if confidence_label == "Medium" else "danger")

        # 3. Role Classification
        raw_text = resume.parsed_text or ""
        role, role_conf = self._classify_role_by_keywords(raw_text)

        # 4. Feature Breakdown Map for UI
        feature_breakdown = {
            "Skills Detected": feature_dict["skills_count"],
            "Experience (yrs)": feature_dict["experience_years"],
            "Education Level": feature_dict["education_level"],
            "ATS Score": feature_dict["ats_score"],
            "Certifications": "Yes" if feature_dict["has_certifications"] > 0 else "No",
            "LinkedIn": "Yes" if feature_dict["has_linkedin"] > 0 else "No",
            "GitHub": "Yes" if feature_dict["has_github"] > 0 else "No",
            "Avg Skill Confidence": f"{feature_dict['avg_skill_confidence'] * 100:.1f}%"
        }

        return {
            "predicted_role": role,
            "role_confidence": role_conf,
            "ml_score": ml_score,
            "hiring_probability": hiring_probability,
            "confidence_score": confidence_val,
            "confidence_label": confidence_label,
            "confidence_class": confidence_class,
            "verdict": verdict,
            "verdict_class": verdict_class,
            "feature_breakdown": feature_breakdown
        }

# Helper for lazy singleton access
_predictor_instance: MLPredictor | None = None

def get_predictor() -> MLPredictor:
    global _predictor_instance
    if _predictor_instance is None:
        _predictor_instance = MLPredictor()
    return _predictor_instance
