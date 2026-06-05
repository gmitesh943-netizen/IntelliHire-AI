import os
import pickle
from sklearn.feature_extraction.text import TfidfVectorizer

# Paths for saved vectorizer and model
VECTORIZER_PATH = os.path.join(os.path.dirname(__file__), 'tfidf_vectorizer.pkl')
MODEL_PATH = os.path.join(os.path.dirname(__file__), 'best_model.pkl')

def load_vectorizer() -> TfidfVectorizer:
    """Load the persisted TF-IDF vectorizer.

    Returns a TfidfVectorizer instance; if the file does not exist,
    a new vectorizer is instantiated (useful for fallback during training).
    """
    if os.path.exists(VECTORIZER_PATH):
        with open(VECTORIZER_PATH, 'rb') as f:
            return pickle.load(f)
    # Fallback – create a fresh vectorizer (will be trained later)
    return TfidfVectorizer(stop_words='english', max_features=5000)

def save_vectorizer(vectorizer: TfidfVectorizer) -> None:
    """Persist the TF-IDF vectorizer to disk for later inference."""
    with open(VECTORIZER_PATH, 'wb') as f:
        pickle.dump(vectorizer, f)

def load_model() -> object:
    """Load the persisted classification model (any sklearn estimator)."""
    if os.path.exists(MODEL_PATH):
        with open(MODEL_PATH, 'rb') as f:
            return pickle.load(f)
    raise FileNotFoundError('Trained model not found. Run training first.')

def save_model(model) -> None:
    """Persist the trained model to disk for later inference."""
    with open(MODEL_PATH, 'wb') as f:
        pickle.dump(model, f)
