"""
Preprocessing pipeline for resume text.
Provides functions for clean text normalization, stopword removal, and preparing text for NLP analysis.
"""
import re

# Standard English stopwords to filter out during preprocessing
DEFAULT_STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "arent",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by",
    "can", "cant", "cannot", "could", "couldnt", "did", "didnt", "do", "does", "doesnt", "doing", "dont",
    "down", "during", "each", "few", "for", "from", "further", "had", "hadnt", "has", "hasnt", "have",
    "havent", "having", "he", "hed", "hell", "hes", "her", "here", "heres", "hers", "herself", "him",
    "himself", "his", "how", "hows", "i", "id", "ill", "im", "ive", "if", "in", "into", "is", "isnt",
    "it", "its", "itself", "lets", "me", "more", "most", "mustnt", "my", "myself", "no", "nor", "not",
    "of", "off", "on", "once", "only", "or", "other", "ought", "our", "ours", "ourselves", "out", "over",
    "own", "same", "shanrent", "she", "shed", "shell", "shes", "should", "shouldnt", "so", "some", "such",
    "than", "that", "thats", "the", "their", "theirs", "them", "themselves", "then", "there", "theres",
    "these", "they", "theyd", "theyll", "theyre", "theyve", "this", "those", "through", "to", "too",
    "under", "until", "up", "very", "was", "wasnt", "we", "wed", "well", "were", "weve", "werent",
    "what", "whats", "when", "whens", "where", "wheres", "which", "while", "who", "whos", "whom",
    "why", "whys", "with", "wont", "would", "wouldnt", "you", "youd", "youll", "youre", "youve",
    "your", "yours", "yourself", "yourselves"
}

def clean_text_normalization(text: str) -> str:
    """
    Perform deep text cleaning and normalization:
    - Normalizes case to lowercase (optional, but good for raw comparison)
    - Collapses multiple consecutive spaces and newlines
    - Removes control characters and weird symbols
    - Retains characters relevant to technical terms (e.g. C++, .NET, C#)
    """
    if not text:
        return ""
    
    # Lowercase the text for consistent preprocessing
    text = text.lower()
    
    # Replace non-breaking spaces and odd unicode spaces with standard space
    text = re.sub(r"[\u00a0\u2000-\u200b\u202f\u205f\u3000\t]", " ", text)
    
    # Keep alphanumeric characters, spaces, and specific technical characters (+, #, ., -)
    # This prevents stripping C++, C#, .NET, etc.
    text = re.sub(r"[^\w\s\+\#\.\-]", " ", text)
    
    # Collapse multiple consecutive spaces
    text = re.sub(r"\s+", " ", text)
    
    return text.strip()

def remove_stopwords(text: str, custom_stopwords: set = None) -> str:
    """
    Removes common stopwords from the normalized text.
    """
    if not text:
        return ""
    
    stopwords = custom_stopwords if custom_stopwords is not None else DEFAULT_STOPWORDS
    
    words = text.split()
    filtered_words = [word for word in words if word not in stopwords]
    
    return " ".join(filtered_words)

def preprocess_pipeline(raw_text: str) -> str:
    """
    Runs the complete preprocessing pipeline:
    1. Clean text normalization
    2. Stopword removal
    """
    cleaned = clean_text_normalization(raw_text)
    preprocessed = remove_stopwords(cleaned)
    return preprocessed
