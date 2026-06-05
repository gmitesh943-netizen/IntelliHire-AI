import json
from typing import List

from sklearn.feature_extraction.text import TfidfVectorizer


class JobVectorizer:
    """TF‑IDF vectorizer for job descriptions.

    The vectorizer is fit on all job descriptions in the database and can
    transform a resume text to the same vector space.
    """

    def __init__(self, stop_words: str = "english"):
        self._vectorizer = TfidfVectorizer(stop_words=stop_words)
        self._is_fitted = False

    def fit(self, documents: List[str]):
        """Fit the TF‑IDF model on a list of job description strings.

        Args:
            documents: List of raw job description texts.
        """
        self._vectorizer.fit(documents)
        self._is_fitted = True
        return self

    def transform(self, document: str):
        """Transform a single document (e.g. a resume) into the TF‑IDF space.

        Returns:
            Sparse matrix with shape (1, n_features).
        """
        if not self._is_fitted:
            raise RuntimeError("JobVectorizer must be fitted before calling transform()")
        return self._vectorizer.transform([document])

    def transform_jobs(self, documents: List[str]):
        """Transform multiple job descriptions (already fitted) for bulk use.
        """
        if not self._is_fitted:
            raise RuntimeError("JobVectorizer must be fitted before calling transform_jobs()")
        return self._vectorizer.transform(documents)

    def to_json(self) -> str:
        """Serialize the fitted vocabulary for caching.
        """
        return json.dumps({"vocabulary": self._vectorizer.vocabulary_})

    @classmethod
    def from_json(cls, data: str):
        """Re‑create a vectorizer from a JSON string.
        """
        payload = json.loads(data)
        obj = cls()
        obj._vectorizer.vocabulary_ = payload["vocabulary"]
        obj._is_fitted = True
        return obj
