from enum import Enum
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field


class AIConfigResponse(BaseModel):
    model: str
    provider: str
    anthropic_configured: bool
    openai_configured: bool
    deepseek_configured: bool


class RecommendedProfile(BaseModel):
    position: str
    age_range: str
    priority: str  # "high" | "medium" | "low"
    reason: str


class SquadAnalysisResponse(BaseModel):
    summary: str
    positional_gaps: list[str]
    age_risks: list[str]
    contract_risks: list[str]
    recommended_profiles: list[RecommendedProfile]
    cached: bool = False


class FitVerdict(str, Enum):
    FILLS_A_GAP = "FILLS_A_GAP"
    UPGRADE = "UPGRADE"
    COVER = "COVER"
    NOT_NEEDED = "NOT_NEEDED"


class PlayerFitResponse(BaseModel):
    """At most two points each way (app/ai/fit.py)."""
    verdict: FitVerdict
    reason: str
    points_for: list[str]
    points_against: list[str]
    cached: bool = False


class PlayerRecommendation(BaseModel):
    player_id: str
    sale_id: str | None = None
    name: str
    position: str | None
    fit_score: int
    reason: str


class MarketRecommendationsResponse(BaseModel):
    recommendations: list[PlayerRecommendation]
    total_candidates: int
    cached: bool = False


class ShortlistPlayerAssessment(BaseModel):
    player_id: str
    name: str
    fit_priority: str  # "high" | "medium" | "low"
    addresses_gap: bool
    reason: str


class ShortlistReviewResponse(BaseModel):
    summary: str
    overall_verdict: str  # "strong" | "adequate" | "weak"
    player_assessments: list[ShortlistPlayerAssessment]
    top_picks: list[str]
    missing_positions: list[str]
    cached: bool = False


class NLSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    # Only players a club could sign here (the market's "buyable" filter):
    # at a club on TransferEx, or a free agent. On unless the caller turns it off.
    buyable: bool = True


class ParsedFilters(BaseModel):
    position: str | None = None
    min_age: int | None = None
    max_age: int | None = None
    min_form_score: float | None = None
    nationalities: list[str] | None = None
    min_height_cm: int | None = None
    open_to_offers: bool | None = None
    buyable: bool = False
    min_value: float | None = None
    max_value: float | None = None
    contract_ends_within_months: int | None = None
    max_wage_weekly: float | None = None
    league: str | None = None
    interpreted_as: str


class NLPlayerSearchResult(BaseModel):
    player_id: str
    name: str
    age: int | None
    position: str | None
    nationality: str | None
    current_club: str | None
    form_score: float | None
    open_to_offers: bool
    # His price: the listing's asking price, else the fee model ("model"); a
    # free agent is "free agent". None when there is neither.
    price: float | None = None
    price_basis: str | None = None
    contract_ends: str | None = None
    wage_weekly: float | None = None
    # Why he matched, in plain words, one per filter that applied.
    why: list[str] = []


class NLSearchResponse(BaseModel):
    players: list[NLPlayerSearchResult]
    filters: ParsedFilters
    total: int


class AIUsageStats(BaseModel):
    total_requests: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_cost_usd: float
    by_endpoint: dict[str, dict]
    note: str


class AIRateLimitStatus(BaseModel):
    used: int
    limit: int
    remaining: int


class PromptInfo(BaseModel):
    key: str
    content: str
    is_overridden: bool
    default_content: str


class PromptOverrideRequest(BaseModel):
    content: str = Field(min_length=1, max_length=20_000)


class OfferCheckRequest(BaseModel):
    offer_id: uuid.UUID | None = None
    terms: dict[str, Any] = Field(default_factory=dict)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    lite: bool = False
    input: Literal["text", "voice"] = "text"


class DraftRequest(BaseModel):
    kind: str = Field(min_length=1, max_length=40)
    id: uuid.UUID
    channel: str | None = Field(default=None, max_length=50)
    intent: str | None = Field(default=None, max_length=200)


class SuggestionUsedRequest(BaseModel):
    feature: str = Field(min_length=1, max_length=80)
    ref: str | None = Field(default=None, max_length=100)


class AnalystContext(BaseModel):
    type: Literal["player", "offer", "deal"]
    id: str = Field(min_length=1, max_length=64)


class AnalystTurn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1, max_length=4000)


class AnalystRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    conversation_id: str | None = Field(default=None, max_length=64)
    history: list[AnalystTurn] = Field(default_factory=list, max_length=10)
    context: AnalystContext | None = None


class AnalystExportRequest(BaseModel):
    title: str = Field(default="TransferEx", max_length=80)
    columns: list[str] = Field(min_length=1, max_length=30)
    headers: list[str] | None = Field(default=None, max_length=30)
    rows: list[dict[str, Any]] = Field(default_factory=list, max_length=500)
    source: str | None = Field(default=None, max_length=300)
