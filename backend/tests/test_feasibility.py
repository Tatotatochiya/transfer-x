""" "Can we sign him?" (app/feasibility): the rules, and what they must never
give away. See docs/feature_spec/deal-feasibility.md."""
import pytest

from app.feasibility import constants as c
from app.feasibility.engine import Inputs, Level, assess, band_for, interpolate
from app.feasibility.rivals import RIVALS, are_rivals
from app.feasibility.schemas import Band

PL = Level("39", 1.0)
PL_EUROPE = Level("39", 1.2, "Champions League")


def _inputs(**over) -> Inputs:
    """A squad player two years from the end of his contract, at a club like ours."""
    return Inputs(**{"contract_years": 2.0, "contract_months": 24, "minutes_share": 0.5, "regular_teammates": 1, "position": "DEF",
                     "club_name": "Leeds", "our_level": PL, "their_level": PL, "fair_value": 20e6, "budget": 80e6,
                     "mid_season": False, **over})


def _part(result, key):
    return next(p for p in result.parts if p.key == key)


# ── The rules ─────────────────────────────────────────────────────────────────


def test_scores_run_in_straight_lines_between_the_points():
    assert interpolate(-1, c.CONTRACT_YEARS) == 1.0 and interpolate(9, c.CONTRACT_YEARS) == 0.1
    assert interpolate(1.5, c.CONTRACT_YEARS) == pytest.approx(0.55)
    assert interpolate(0.75, c.COST_TO_BUDGET) == pytest.approx(0.7)
    assert sum(c.WEIGHTS.values()) == 100


def test_the_bands_start_where_the_spec_says():
    assert [band_for(s) for s in (70, 69.9, 45, 44.9, 25, 24.9)] == [
        Band.FEASIBLE, Band.CHALLENGING, Band.CHALLENGING, Band.UNLIKELY, Band.UNLIKELY, Band.VERY_UNLIKELY]


def test_not_listed_with_a_year_or_more_left_is_challenging_at_best():
    easy = {"minutes_share": 0.1, "our_level": PL_EUROPE}
    assert assess(_inputs(**easy, contract_years=0.9)).band == Band.FEASIBLE
    r = assess(_inputs(**easy, contract_years=1.0))
    assert r.band == Band.CHALLENGING
    assert (r.parts[0].key, r.parts[0].limits, r.parts[0].helps) == ("availability", True, "against")
    assert assess(_inputs(**easy, contract_years=5.0, listed=True)).band == Band.FEASIBLE


def test_no_contract_date_is_treated_as_not_for_sale_and_says_so():
    r = assess(_inputs(minutes_share=0.1, our_level=PL_EUROPE, contract_years=None))
    assert r.band == Band.CHALLENGING
    assert r.parts[0].reason == "Not listed, and we don't know when his contract ends"
    assert r.parts[0].known is False


def test_a_regular_starter_who_isnt_listed_is_unlikely_at_best():
    r = assess(_inputs(minutes_share=0.70, contract_years=1.0, our_level=PL_EUROPE, fair_value=1e6))
    assert r.band == Band.UNLIKELY
    assert [p.key for p in r.parts[:2]] == ["availability", "importance"]
    assert assess(_inputs(minutes_share=0.69, contract_years=1.0, our_level=PL_EUROPE, fair_value=1e6)).band == Band.CHALLENGING


def test_a_rival_sells_only_a_player_it_has_listed():
    assert assess(_inputs(rivals=True, contract_years=0.4, minutes_share=0.1)).band == Band.UNLIKELY
    r = assess(_inputs(rivals=True, listed=True, minutes_share=0.1, our_level=PL_EUROPE))
    assert r.band in (Band.FEASIBLE, Band.CHALLENGING) and not _part(r, "rivalry").limits
    assert _part(r, "rivalry").reason == "Leeds are your rivals"


def test_a_player_we_cant_pay_for_is_unlikely_at_best():
    r = assess(_inputs(listed=True, asking_price=81e6, minutes_share=0.1, our_level=PL_EUROPE))
    assert r.band == Band.UNLIKELY
    assert r.parts[0].reason == "His £81m asking price is more than your remaining transfer budget"
    assert assess(_inputs(listed=True, asking_price=80e6, minutes_share=0.1, our_level=PL_EUROPE)).band == Band.FEASIBLE
    assert assess(_inputs(budget=0.0)).band in (Band.UNLIKELY, Band.VERY_UNLIKELY)


def test_two_serious_obstacles_make_it_very_unlikely():
    assert assess(_inputs(rivals=True, minutes_share=0.9)).band == Band.VERY_UNLIKELY
    assert assess(_inputs(fair_value=90e6, minutes_share=0.9)).band == Band.VERY_UNLIKELY


def test_a_release_clause_counts_only_if_we_can_pay_it():
    r = assess(_inputs(release_clause=40e6, contract_years=4, minutes_share=0.9, rivals=True, fair_value=90e6))
    assert not any(p.limits for p in r.parts)
    assert _part(r, "availability").reason == "His £40m release clause is within your transfer budget"
    r = assess(_inputs(release_clause=100e6, contract_years=4, contract_months=48))
    assert _part(r, "availability").reason == "Not listed, with 4 years left on his contract"


def test_under_60_of_the_100_known_is_not_enough():
    few = {"our_level": None, "their_level": None, "fair_value": None}  # 50 known
    assert assess(_inputs(**few)).band == Band.NOT_ENOUGH_INFORMATION
    r = assess(_inputs(**{**few, "fair_value": 20e6}))                  # 65 known
    assert r.band != Band.NOT_ENOUGH_INFORMATION
    assert [p.key for p in r.parts if not p.known] == ["pull", "rivalry"] == [p.key for p in r.parts[-2:]]


def test_a_free_agent_has_no_club_to_weigh():
    r = assess(Inputs(free_agent=True))
    assert r.band == Band.FEASIBLE
    assert {p.key for p in r.parts} == {"availability", "affordability", "timing"}
    assert "None" not in " ".join(p.reason for p in r.parts)


def test_a_listed_regular_isnt_shown_as_a_point_in_favour():
    p = _part(assess(_inputs(listed=True, minutes_share=0.91)), "importance")
    assert (p.helps, p.reason) == ("neutral", "Plays 91% of league minutes")


def test_a_fringe_player_may_step_down_for_minutes():
    low = _part(assess(_inputs(their_level=PL_EUROPE, minutes_share=0.1)), "pull")
    assert low.helps == "neutral" and low.reason == "You aren't in Europe; Leeds are in the Champions League"
    assert _part(assess(_inputs(their_level=PL_EUROPE, minutes_share=0.5)), "pull").helps == "against"


@pytest.mark.parametrize("years,months,text", [
    (0.02, 0, "in the last month of his contract"), (0.1, 1, "with 1 month left"), (0.9, 11, "with 11 months left"),
    (1.0, 12, "with 1 year left"), (3.5, 42, "with 3 years 6 months left"), (-0.1, -1, "but his contract has run out")])
def test_contract_time_reads_as_it_does_on_the_page(years, months, text):
    assert text in _part(assess(_inputs(contract_years=years, contract_months=months)), "availability").reason


def test_rivals_work_both_ways_and_each_pair_is_two_clubs():
    assert are_rivals("42", "47") and are_rivals("47", "42")
    assert not are_rivals("42", "49") and not are_rivals(None, "47") and not are_rivals(None, None)
    assert all(len(pair) == 2 for pair in RIVALS)
