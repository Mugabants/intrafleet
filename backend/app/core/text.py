import re


def slugify(text: str) -> str:
    """Lower-case words joined by hyphens, for organization slugs."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]
