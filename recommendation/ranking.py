from typing import List, Dict


def rank_jobs(similarity_scores, jobs, top_n=5, min_match=0.0):
    """Rank jobs by cosine similarity.

    Args:
        similarity_scores (list[float]): similarity for each job in the same order as ``jobs``.
        jobs (list[object]): list of Job model instances.
        top_n (int): number of top matches to return.
        min_match (float): optional lower bound (0‑1) for a job to be considered.

    Returns:
        List[Dict]: each dict contains ``job_id``, ``title``, ``match_percentage`` and ``confidence``.
    """
    # Pair each job with its similarity score
    paired = [
        {
            "job_id": job.id,
            "title": job.title,
            "description": job.description,
            "required_skills": job.required_skills,
            "match_percentage": round(score * 100, 2),
            # In this simple engine confidence equals the match percentage;
            # in a real system you could combine additional signals.
            "confidence": round(score * 100, 2),
        }
        for job, score in zip(jobs, similarity_scores)
        if score >= min_match
    ]
    # Sort descending by match percentage
    paired.sort(key=lambda x: x["match_percentage"], reverse=True)
    return paired[:top_n]
