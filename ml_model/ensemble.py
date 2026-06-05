"""
ml_model/ensemble.py
--------------------
Soft-voting ensemble classifier for IntelliHire AI candidate scoring.
"""

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression

# Hyperparameters
RANDOM_SEED = 42
LR_MAX_ITER = 500
RF_N_ESTIMATORS = 150
RF_MAX_DEPTH = 8


class EnsembleClassifier:
    """
    Soft-vote ensemble combining Logistic Regression and Random Forest.

    Both models contribute equally (50/50 weight) to the final probability.
    This typically yields better generalisation than either model alone.
    """

    def __init__(self):
        # Logistic Regression — linear, fast, interpretable
        self.lr = LogisticRegression(
            C=1.0,
            max_iter=LR_MAX_ITER,
            random_state=RANDOM_SEED,
            solver="lbfgs",
        )
        # Random Forest — handles non-linear interactions between features
        self.rf = RandomForestClassifier(
            n_estimators=RF_N_ESTIMATORS,
            max_depth=RF_MAX_DEPTH,
            random_state=RANDOM_SEED,
            n_jobs=-1,           # Use all CPU cores
            class_weight="balanced",   # Handle class imbalance
        )

    def fit(self, X: np.ndarray, y: np.ndarray) -> "EnsembleClassifier":
        """Train both sub-models on the full training set."""
        self.lr.fit(X, y)
        self.rf.fit(X, y)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Return averaged probability matrix (n_samples × 2)."""
        lr_proba = self.lr.predict_proba(X)  # shape: (n, 2)
        rf_proba = self.rf.predict_proba(X)  # shape: (n, 2)
        # Soft-vote: equal weight average
        return (lr_proba + rf_proba) / 2.0

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Predict binary class using 0.5 threshold on ensemble probability."""
        proba = self.predict_proba(X)
        return (proba[:, 1] >= 0.5).astype(int)
