from flask import request

from security import parse_int, sanitize_text

def parse_filters(args):
    """Parse query parameters into a dictionary of filter options.
    Supported parameters:
        - limit: int, maximum number of recommendations (default 10)
        - location: str, filter jobs by location keyword (optional)
        - min_salary: int, minimum salary filter (optional)
        - skills: str, comma‑separated list of required skill keywords (optional)
    Returns a dict that can be passed directly to ``JobRecommender.recommend``.
    """
    filters = {}
    # limit
    try:
        limit = parse_int(args.get('limit', 10), default=10, minimum=1, maximum=50)
        if limit > 0:
            filters['limit'] = limit
    except ValueError:
        pass
    # location
    location = sanitize_text(args.get('location'), max_length=120)
    if location:
        filters['location'] = location
    # min_salary
    try:
        min_salary = parse_int(args.get('min_salary'), default=0, minimum=0, maximum=10000000)
        filters['min_salary'] = min_salary
    except (TypeError, ValueError):
        pass
    # skills (comma separated)
    skills = sanitize_text(args.get('skills'), max_length=500)
    if skills:
        filters['skills'] = [sanitize_text(s, max_length=80) for s in skills.split(',') if sanitize_text(s, max_length=80)]
    return filters
