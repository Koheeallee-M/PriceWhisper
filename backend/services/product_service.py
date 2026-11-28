import re
import unicodedata


def normalize_product_text(text):
    """Normalize a title for more consistent text comparison."""

    text = unicodedata.normalize("NFKD", text or "")

    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )

    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)

    return " ".join(text.split())
