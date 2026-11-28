import re
import unicodedata
from difflib import SequenceMatcher
from .product_service import normalize_product_text

def get_product_tokens(text):
    """Split a normalized title into useful comparison tokens."""
    ignored_words = {
        "the", "and", "for", "with", "from", "new",
        "official", "original", "best", "buy", "sale",
        "in", "on", "at", "by", "a", "an"
    }

    return {
        token
        for token in normalize_product_text(text).split()
        if token not in ignored_words
    }


def get_model_tokens(text):
    """Find tokens containing both letters and digits."""
    tokens = get_product_tokens(text)

    return {
        token for token in tokens
        if any(char.isalpha() for char in token)
        and any(char.isdigit() for char in token)
    }


def calculate_match_score(query, product_name):
    """Return a text similarity score between 0 and 1."""
    normalized_query = normalize_product_text(query)
    normalized_name = normalize_product_text(product_name)

    if not normalized_query or not normalized_name:
        return 0.0

    query_tokens = get_product_tokens(normalized_query)
    name_tokens = get_product_tokens(normalized_name)

    if not query_tokens or not name_tokens:
        return 0.0

    shared_tokens = query_tokens & name_tokens
    all_tokens = query_tokens | name_tokens

    token_similarity = len(shared_tokens) / len(all_tokens)

    title_similarity = SequenceMatcher(
        None,
        normalized_query,
        normalized_name
    ).ratio()

    query_models = get_model_tokens(normalized_query)
    name_models = get_model_tokens(normalized_name)
    shared_models = query_models & name_models

    # Matching model identifiers provide a strong additional signal.
    if shared_models:
        return min(
            1.0,
            0.65 + (0.20 * title_similarity)
            + (0.15 * token_similarity)
        )

    return (
        0.55 * token_similarity
        + 0.45 * title_similarity
    )