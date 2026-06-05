import numpy as np
from sklearn.metrics.pairwise import cosine_similarity


def compute_cosine_similarity(resume_vec, job_matrix):
    """Calculate cosine similarity between a single resume vector and a matrix of job vectors.

    Args:
        resume_vec: sparse vector (1 x n) representing the resume TF‑IDF features.
        job_matrix: sparse matrix (m x n) where each row is a job description vector.

    Returns:
        np.ndarray of shape (m,) with similarity scores in the range [0, 1].
    """
    if resume_vec.shape[1] != job_matrix.shape[1]:
        raise ValueError("Resume vector and job matrix must have the same dimensionality")
    # sklearn returns a 2‑D array; flatten to 1‑D for easier handling
    sim = cosine_similarity(resume_vec, job_matrix)
    return sim.flatten()
