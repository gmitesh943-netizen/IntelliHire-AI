"""
ml_model/train_model.py
-----------------------
ML training pipeline for IntelliHire AI candidate scoring.

Pipeline steps:
  1. Load / generate dataset.csv
  2. Feature engineering & StandardScaler normalization
  3. Train-test split (80 / 20)
  4. Train Logistic Regression  (fast, interpretable)
  5. Train Random Forest        (robust, non-linear)
  6. Ensemble: soft-vote average of both models' probabilities
  7. Evaluate: accuracy, ROC-AUC, classification report, confusion matrix
  8. Save best pipeline to model.pkl + scaler to scaler.pkl

Run:  python -m ml_model.train_model
"""

import os
import pickle

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from ml_model.dataset import DATASET_PATH, load_dataset
from ml_model.preprocessing import FEATURE_COLUMNS, SCALER_PATH

# ── Paths ─────────────────────────────────────────────────────────────────────
MODEL_DIR = os.path.dirname(__file__)
MODEL_PATH = os.path.join(MODEL_DIR, "model.pkl")

from ml_model.ensemble import EnsembleClassifier, RANDOM_SEED
TEST_SIZE = 0.20


# ── Main Training Routine ─────────────────────────────────────────────────────

def train() -> None:
    """
    Full training pipeline:
      load -> split -> scale -> fit -> evaluate -> save
    """

    print("\n" + "=" * 60)
    print("  IntelliHire AI - ML Training Pipeline")
    print("=" * 60)

    # ── Step 1: Load dataset ───────────────────────────────────────────
    df = load_dataset(DATASET_PATH)

    X = df[FEATURE_COLUMNS].values.astype(np.float64)
    y = df["hired"].values.astype(int)

    print(f"\n[train] Dataset shape  : {X.shape}")
    print(f"[train] Class balance  : {np.bincount(y)} (0=Rejected, 1=Hired)")
    print(f"[train] Hire rate      : {y.mean():.1%}")

    # ── Step 2: Train / test split ─────────────────────────────────────
    X_train, X_test, y_train, y_test = train_test_split(
        X, y,
        test_size=TEST_SIZE,
        random_state=RANDOM_SEED,
        stratify=y,          # Keep class ratio in both splits
    )
    print(f"\n[train] Train samples  : {len(X_train)}")
    print(f"[train] Test  samples  : {len(X_test)}")

    # ── Step 3: Normalise features ─────────────────────────────────────
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    # ── Step 4 & 5: Train ensemble model ───────────────────────────────
    print("\n[train] Training Logistic Regression + Random Forest ensemble...")
    model = EnsembleClassifier()
    model.fit(X_train_scaled, y_train)
    print("[train] Training complete [OK]")

    # ── Step 6: Evaluate ───────────────────────────────────────────────
    y_pred = model.predict(X_test_scaled)
    y_proba = model.predict_proba(X_test_scaled)[:, 1]

    accuracy = accuracy_score(y_test, y_pred)
    roc_auc = roc_auc_score(y_test, y_proba)
    cm = confusion_matrix(y_test, y_pred)

    print("\n" + "-" * 60)
    print("  MODEL EVALUATION METRICS")
    print("-" * 60)
    print(f"  Accuracy   : {accuracy:.4f}  ({accuracy:.1%})")
    print(f"  ROC-AUC    : {roc_auc:.4f}")
    print(f"\n  Confusion Matrix:")
    print(f"    TN={cm[0][0]:4d}  FP={cm[0][1]:4d}")
    print(f"    FN={cm[1][0]:4d}  TP={cm[1][1]:4d}")
    print(f"\n  Classification Report:")
    print(classification_report(y_test, y_pred, target_names=["Rejected", "Hired"]))
    print("-" * 60)

    # ── Step 7: Save model + scaler ────────────────────────────────────
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(model, f)
    print(f"\n[train] Model saved  -> {MODEL_PATH}")

    with open(SCALER_PATH, "wb") as f:
        pickle.dump(scaler, f)
    print(f"[train] Scaler saved -> {SCALER_PATH}")

    print("\n[train] [OK] Pipeline complete. Ready for predictions.\n")


# Allow running directly: python -m ml_model.train_model
if __name__ == "__main__":
    train()
