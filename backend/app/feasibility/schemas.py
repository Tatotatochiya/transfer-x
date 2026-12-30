import enum
import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.feasibility.constants import BATCH_MAX


class Band(str, enum.Enum):
    FEASIBLE = "FEASIBLE"
    CHALLENGING = "CHALLENGING"
    UNLIKELY = "UNLIKELY"
    VERY_UNLIKELY = "VERY_UNLIKELY"
    NOT_ENOUGH_INFORMATION = "NOT_ENOUGH_INFORMATION"


class Part(BaseModel):
    key: Literal["availability", "importance", "pull", "rivalry", "affordability", "timing"]
    known: bool
    helps: Literal["for", "neutral", "against"]
    reason: str
    # An obstacle that caps the band whatever the rest say: his club hasn't
    # listed him, he's a regular starter, they're our rivals, or he costs more
    # than we have left.
    limits: bool = False


class Feasibility(BaseModel):
    """No total: a number out of 100 would read as a probability."""
    band: Band
    # The strongest first, then what isn't known.
    parts: list[Part]


class BatchRequest(BaseModel):
    player_ids: list[uuid.UUID] = Field(max_length=BATCH_MAX)


class BatchResponse(BaseModel):
    # Players with no result (our own, or at clubs outside TransferEx) are left out.
    results: dict[uuid.UUID, Feasibility]
