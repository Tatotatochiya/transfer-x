"""The rules for "Can we sign him?". Pure: no database, no clock.

`Inputs` holds only what the viewing club may already see, or its own budget.
Don't add a seller's finances or anything about another club's interest
(docs/feature_spec/deal-feasibility.md, Confidentiality).
"""
from dataclasses import dataclass

from app.feasibility import constants as c
from app.feasibility.schemas import Band, Feasibility, Part
from app.notifications.copy import money

_ORDER = [Band.VERY_UNLIKELY, Band.UNLIKELY, Band.CHALLENGING, Band.FEASIBLE]
_POSITION = {"GK": ("goalkeeper", "goalkeepers"), "DEF": ("defender", "defenders"),
             "MID": ("midfielder", "midfielders"), "FWD": ("forward", "forwards")}


@dataclass(frozen=True)
class Level:
    """How strong a club is: its league, and any European competition."""
    league_id: str
    value: float
    europe: str | None = None


@dataclass(frozen=True)
class Inputs:
    free_agent: bool = False
    # Availability
    listed: bool = False            # for sale, on a listing this club can see
    loan_only: bool = False         # listed, but only for loan
    contract_years: float | None = None
    contract_months: int | None = None  # the same, for the wording
    asking_price: float | None = None
    release_clause: float | None = None
    # Importance to his club
    minutes_share: float | None = None
    last_season: bool = False       # the share is last season's
    missed_some: bool = False       # it leaves out matches he missed injured or banned
    minutes_club: str | None = None  # where he played them, if not his club now
    # Set when he has lost his place, with minutes_share then from his recent
    # matches: minutes a league match (recently, before that).
    lost_place: tuple[float, float] | None = None
    regular_teammates: int | None = None  # in his position; None when we can't tell
    position: str | None = None
    # The two clubs
    club_name: str = "His club"
    our_level: Level | None = None
    their_level: Level | None = None
    rivals: bool = False
    # Money and time
    fair_value: float | None = None
    budget: float | None = None
    mid_season: bool | None = None  # the window he'd move in; None when none is set up


def interpolate(x: float, points) -> float:
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def _contract(i: Inputs) -> str:
    """In calendar months, as the player page counts them (FactsStrip)."""
    if i.contract_years <= 0:
        return "but his contract has run out"
    if not i.contract_months or i.contract_months < 1:
        return "in the last month of his contract"
    years, months = divmod(i.contract_months, 12)
    left = " ".join(f"{n} {word}{'s' if n != 1 else ''}" for n, word in ((years, "year"), (months, "month")) if n)
    return f"with {left} left on his contract"


def cost_of(i: Inputs) -> tuple[float, str] | None:
    """What he'd cost us, and what that figure is."""
    known = [(v, what) for v, what in ((i.asking_price, "asking price"), (i.release_clause, "release clause")) if v]
    if known:
        return min(known)
    return (i.fair_value, "model value") if i.fair_value else None


def _availability(i: Inputs, clause_in_reach: bool) -> tuple[float | None, str]:
    if i.free_agent:
        return 1.0, "A free agent, with no club to agree a fee with"
    if i.listed:
        return 1.0, f"Listed for sale at {money(i.asking_price)}" if i.asking_price else "Listed for sale"
    if clause_in_reach:
        return 1.0, f"His {money(i.release_clause)} release clause is within your transfer budget"
    listed = "Listed for loan, not for sale" if i.loan_only else "Not listed"
    if i.contract_years is None:
        return None, f"{listed}, and we don't know when his contract ends"
    return interpolate(i.contract_years, c.CONTRACT_YEARS), f"{listed}, {_contract(i)}"


def _importance(i: Inputs) -> tuple[float | None, str]:
    if i.minutes_share is None:
        return None, "We don't know how much he plays"
    score = interpolate(i.minutes_share, c.MINUTES_SHARE)
    if i.regular_teammates is not None:
        score += c.DEPTH_STEP if i.regular_teammates >= c.DEPTH_COVER else -c.DEPTH_STEP if i.regular_teammates == 0 else 0
    score = min(1.0, max(0.0, score))
    if i.listed:
        score = max(score, c.LISTED_IMPORTANCE)
    if i.lost_place:
        now, before = i.lost_place
        minutes = f"{round(now)} minutes a match" if round(now) else "no minutes"
        at = f" at {i.minutes_club}" if i.minutes_club else ""
        return score, (f"Has lost his place{at}: {minutes} in the last {c.PLACE_MATCHES} league matches, "
                       f"{round(before)} {'a match ' if not round(now) else ''}before")
    played = "Played" if i.last_season else "Plays"
    reason = f"{played} {round(i.minutes_share * 100)}% of league minutes"
    if i.minutes_club:
        reason += f" for {i.minutes_club}"
    if i.last_season:
        reason += " last season"
    if i.missed_some:
        reason += " when available"
    if i.regular_teammates is not None and i.position in _POSITION:
        one, many = _POSITION[i.position]
        n = i.regular_teammates
        if n >= c.DEPTH_COVER:
            reason += f", and {i.club_name} have {n} other regular {many}"
        elif n == 0:
            reason += f", and {i.club_name} have no other regular {one}"
    return score, reason


def _pull(i: Inputs) -> tuple[float | None, str]:
    ours, theirs = i.our_level, i.their_level
    if ours is None or theirs is None:
        return None, "We can't compare the two clubs' levels"
    score = interpolate(ours.value - theirs.value, c.LEVEL_GAP)
    if i.minutes_share is not None and i.minutes_share < c.FRINGE_SHARE:
        score = max(score, c.FRINGE_PULL)
    if ours.league_id != theirs.league_id:
        gap = ours.value - theirs.value
        return score, (f"You play at a similar level to {i.club_name}" if abs(gap) < 0.05 else
                       f"You play at a {'higher' if gap > 0 else 'lower'} level than {i.club_name}")
    if ours.europe == theirs.europe:
        return score, f"You play at the same level as {i.club_name}"
    us = f"You're in the {ours.europe}" if ours.europe else "You aren't in Europe"
    them = f"{i.club_name} are in the {theirs.europe}" if theirs.europe else f"{i.club_name} aren't in Europe"
    return score, f"{us}; {them}"


def _rivalry(i: Inputs) -> tuple[float | None, str]:
    if i.rivals:
        return c.RIVAL, f"{i.club_name} are your rivals"
    if i.our_level is None or i.their_level is None:
        return None, f"We don't know whether you and {i.club_name} share a league"
    if i.our_level.league_id == i.their_level.league_id:
        return c.SAME_LEAGUE, f"{i.club_name} are in your league"
    return c.OTHER_LEAGUE, f"{i.club_name} are in another league"


def _affordability(i: Inputs) -> tuple[float | None, str]:
    if i.free_agent:
        return 1.0, "No transfer fee"
    cost = cost_of(i)
    if cost is None:
        return None, "We don't have a price or a model value for him"
    if i.budget is None:
        return None, "Your club has no transfer budget set"
    amount, what = cost
    ratio = amount / i.budget if i.budget > 0 else float("inf")
    subject = f"His {money(amount)} {what}"
    if ratio > 1:
        return interpolate(ratio, c.COST_TO_BUDGET), f"{subject} is more than your remaining transfer budget"
    return interpolate(ratio, c.COST_TO_BUDGET), \
        f"{subject} is {max(1, round(ratio * 100))}% of your remaining transfer budget"


def _timing(i: Inputs) -> tuple[float | None, str]:
    if i.free_agent:
        return 1.0, "Free agents can join at any time"
    if i.mid_season is None:
        return None, "No transfer window is set up"
    if i.mid_season and i.minutes_share is not None and i.minutes_share >= c.STARTER_SHARE:
        return c.STARTER_MID_SEASON, "Clubs rarely sell a regular starter mid-season"
    return 1.0, "Nothing about the timing stands in the way"


def band_for(score: float) -> Band:
    return next((Band(name) for floor, name in c.BAND_FLOORS if score >= floor), Band.VERY_UNLIKELY)


def _limits(i: Inputs, clause_in_reach: bool) -> dict[str, Band]:
    """The best band each obstacle allows, whatever the total."""
    if i.free_agent:
        return {}
    out: dict[str, Band] = {}
    on_offer = i.listed or clause_in_reach
    leaving = i.contract_years is not None and i.contract_years < c.OPEN_CONTRACT_YEARS
    if not on_offer and not leaving:
        out["availability"] = Band.CHALLENGING
        if i.minutes_share is not None and i.minutes_share >= c.STARTER_SHARE:
            out["importance"] = Band.UNLIKELY
    if i.rivals and not on_offer:
        out["rivalry"] = Band.UNLIKELY
    cost = cost_of(i)
    if cost is not None and i.budget is not None and cost[0] > i.budget:
        out["affordability"] = Band.UNLIKELY
    return out


def assess(i: Inputs) -> Feasibility:
    clause_in_reach = bool(i.release_clause) and i.budget is not None and i.release_clause <= i.budget
    scored: dict[str, tuple[float | None, str]] = {
        "availability": _availability(i, clause_in_reach),
        "affordability": _affordability(i),
        "timing": _timing(i),
    }
    if not i.free_agent:  # there is no club to weigh these against
        scored |= {"importance": _importance(i), "pull": _pull(i), "rivalry": _rivalry(i)}

    possible = sum(c.WEIGHTS[k] for k in scored)
    known = {k: s for k, (s, _) in scored.items() if s is not None}
    weight = sum(c.WEIGHTS[k] for k in known)
    limits = _limits(i, clause_in_reach)
    if weight < c.MIN_KNOWN * possible:
        band = Band.NOT_ENOUGH_INFORMATION
    else:
        score = 100 * sum(c.WEIGHTS[k] * s for k, s in known.items()) / weight
        band = min([band_for(score), *limits.values()], key=_ORDER.index)
        if sum(b == Band.UNLIKELY for b in limits.values()) >= 2:
            band = Band.VERY_UNLIKELY

    def helps(key: str) -> str:
        score = scored[key][0]
        if key in limits:
            return "against"
        # Nothing wrong with the timing isn't a point in favour, and nor are
        # the minutes of a regular his club happens to have listed.
        if score is None or (key == "timing" and score == 1) or (
                key == "importance" and i.listed and score == c.LISTED_IMPORTANCE):
            return "neutral"
        return "for" if score >= 0.7 else "against" if score < 0.4 else "neutral"

    def order(key: str) -> tuple:
        """Obstacles, in the order of WEIGHTS; then points for and against,
        the strongest first; then the rest; then what isn't known."""
        score = scored[key][0]
        if key in limits:
            return (0, list(c.WEIGHTS).index(key))
        if score is None:
            return (3, 0)
        return (2 if helps(key) == "neutral" else 1, -c.WEIGHTS[key] * abs(score - 0.5))

    return Feasibility(band=band, parts=[
        Part(key=k, known=scored[k][0] is not None, helps=helps(k), reason=scored[k][1], limits=k in limits)
        for k in sorted(scored, key=order)])
