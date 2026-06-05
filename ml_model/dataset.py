"""
ml_model/dataset.py
-------------------
Synthetic candidate dataset generator for IntelliHire AI ML training.

Generates a realistic 1,000-row CSV with 8 numerical features and a binary
'hired' target label. The distribution is calibrated so that high ATS scores,
more skills, and more experience genuinely raise hire probability — making the
trained model behave realistically.

Run directly:  python -m ml_model.dataset
"""

import os
import random

import numpy as np
import pandas as pd

# ── Reproducibility ──────────────────────────────────────────────────────────
RANDOM_SEED = 42
np.random.seed(RANDOM_SEED)
random.seed(RANDOM_SEED)

# Dataset saved alongside this module
DATASET_PATH = os.path.join(os.path.dirname(__file__), "dataset.csv")

# ── Education encoding map ────────────────────────────────────────────────────
EDUCATION_LEVELS = {
    "none": 0,
    "diploma": 1,
    "bachelor": 2,
    "master": 3,
    "phd": 4,
}


def _education_label_to_int(label: str) -> int:
    """Convert education label string to integer encoding."""
    return EDUCATION_LEVELS.get(label.lower(), 0)


def _compute_hire_probability(row: dict) -> float:
    """
    Heuristic function to derive a realistic hire probability [0–1]
    from the raw feature values.  Weights below are intentionally
    approximate so that the ML model has a real signal to learn.
    """
    score = 0.0
    score += (row["ats_score"] / 100) * 0.30          # ATS quality (30 %)
    score += min(row["skills_count"] / 15, 1.0) * 0.25  # Skill breadth (25 %)
    score += min(row["experience_years"] / 10, 1.0) * 0.20  # Experience (20 %)
    score += (row["education_level"] / 4) * 0.10       # Education (10 %)
    score += row["avg_skill_confidence"] * 0.10        # Skill quality (10 %)
    score += row["has_certifications"] * 0.03          # Certifications (3 %)
    score += row["has_linkedin"] * 0.01                # LinkedIn (1 %)
    score += row["has_github"] * 0.01                  # GitHub (1 %)

    # Add a small amount of noise to simulate real-world variability
    noise = np.random.normal(0, 0.05)
    return float(np.clip(score + noise, 0.0, 1.0))


def generate_dataset(n_samples: int = 1000) -> pd.DataFrame:
    """
    Generate a synthetic candidate dataset.

    Parameters
    ----------
    n_samples : int
        Number of candidate records to generate (default 1 000).

    Returns
    -------
    pd.DataFrame  with columns:
        skills_count, experience_years, education_level, ats_score,
        has_certifications, has_linkedin, has_github,
        avg_skill_confidence, hired
    """
    rows = []
    for _ in range(n_samples):
        # ── Raw features ──────────────────────────────────────────────────
        skills_count = int(np.random.poisson(lam=6))           # avg 6 skills
        skills_count = max(0, min(skills_count, 20))

        experience_years = max(0, int(np.random.gamma(shape=2, scale=2.5)))
        experience_years = min(experience_years, 20)

        # Weighted distribution: bachelor degrees most common
        edu_weights = [0.05, 0.10, 0.50, 0.28, 0.07]
        education_level = int(np.random.choice([0, 1, 2, 3, 4], p=edu_weights))

        ats_score = float(np.clip(np.random.normal(loc=65, scale=20), 0, 100))
        has_certifications = int(random.random() < 0.40)       # 40 % have certs
        has_linkedin = int(random.random() < 0.65)             # 65 % on LinkedIn
        has_github = int(random.random() < 0.45)               # 45 % have GitHub

        # Average NLP confidence for extracted skills (0–1)
        avg_skill_confidence = float(np.clip(np.random.normal(0.65, 0.15), 0, 1))

        row = {
            "skills_count": skills_count,
            "experience_years": experience_years,
            "education_level": education_level,
            "ats_score": round(ats_score, 2),
            "has_certifications": has_certifications,
            "has_linkedin": has_linkedin,
            "has_github": has_github,
            "avg_skill_confidence": round(avg_skill_confidence, 4),
        }

        # ── Target label ─────────────────────────────────────────────────
        hire_prob = _compute_hire_probability(row)
        row["hired"] = int(random.random() < hire_prob)

        rows.append(row)

    df = pd.DataFrame(rows)
    return df


def save_dataset(df: pd.DataFrame, path: str = DATASET_PATH) -> None:
    """Save the generated DataFrame to CSV."""
    df.to_csv(path, index=False)
    print(f"[dataset] Saved {len(df)} rows -> {path}")


def load_dataset(path: str = DATASET_PATH) -> pd.DataFrame:
    """
    Load the candidate dataset from CSV.
    Auto-generates a fresh one if the file does not exist.
    """
    if not os.path.exists(path):
        print("[dataset] dataset.csv not found - generating fresh dataset...")
        df = generate_dataset()
        save_dataset(df, path)
    else:
        df = pd.read_csv(path)
        print(f"[dataset] Loaded {len(df)} rows from {path}")
    return df


# Allow running directly: python -m ml_model.dataset
if __name__ == "__main__":
    df = generate_dataset(n_samples=1000)
    save_dataset(df)
    print(df.describe())
    print(f"\nHire rate: {df['hired'].mean():.1%}")
