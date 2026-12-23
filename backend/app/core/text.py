import re
from typing import Annotated

from pydantic import AfterValidator, Field, StringConstraints


def required_text(max_length: int):
    """Text a record can't do without: spaces around it are dropped, and spaces alone don't count."""
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


# a number plate, with any run of spaces typed inside it made one space
Registration = Annotated[required_text(32), AfterValidator(lambda s: " ".join(s.split()))]

# Largest values the database columns hold with room to spare. Beyond these Postgres refuses the whole save.
OdometerKm = Annotated[float, Field(ge=0, le=9_999_999)]
Money = Annotated[float, Field(ge=0, le=9_999_999_999)]
Litres = Annotated[float, Field(gt=0, le=100_000)]
PricePerLitre = Annotated[float, Field(ge=0, le=99_999)]


def slugify(text: str) -> str:
    """Lower-case words joined by hyphens, for organization slugs."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]
