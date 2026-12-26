"""What every AI answer goes through before anyone reads it (app/ai/text.py)."""
import pytest

from app.ai.text import clean, clean_list, keep_known_figures, respects_range, sentences, shorten, tidy

FACTS = {"fee": 10_000_000, "fair": 12_900_000, "gap_pct": -22.5, "sell_on": 0.1, "note": "we want 25m", "moved": "£4m"}


@pytest.mark.parametrize("text, kept", [
    ("Their £10m is 22% below the £12.9m fair value.", True),
    ("Ask for a 10% sell-on.", True),                 # 0.1 in the facts
    ("You want £25m, and moved £4m.", True),          # written inside a fact's text
    ("It could reach £18m.", False),
    ("That's 40% above.", False),
])
def test_a_sentence_with_a_figure_we_did_not_give_is_dropped(text, kept):
    assert keep_known_figures(f"First things first. {text}", FACTS) == ("First things first. " + text if kept else "First things first.")


@pytest.mark.parametrize("text, facts, kept", [("From €10m.", [10_800_000], True), ("About £2m.", [2_900_000], False)])
def test_rounding_down_is_allowed_only_when_its_close(text, facts, kept):
    assert bool(keep_known_figures(text, facts)) is kept


def test_an_initial_doesnt_end_a_sentence():
    assert sentences("Sign C. Bradley now. He is 22.") == ["Sign C. Bradley now.", "He is 22."]


def test_a_fee_outside_the_range_cant_be_called_inside_it():
    assert not respects_range("£18.5m sits inside the model's range.", 9.4e6, 16.4e6)
    assert respects_range("£13m is inside the £9.4m to £16.4m range.", 9.4e6, 16.4e6)
    assert respects_range("£18.5m is above the range.", 9.4e6, 16.4e6)


def test_plain_words():
    assert tidy("- **Sign** him by 2027-01-31\non £5k/wk, for £45.75m") == "Sign him by 31 Jan 2027 on £5k a week, for £45.8m"


def test_short_enough():
    assert shorten("One two three. Four five six. Seven eight nine.", 6) == "One two three. Four five six."
    assert clean(None) == ""


def test_lists_are_short_and_hold_only_text():
    assert clean_list(["One.", "One.", 3, None, "Two.", "Three."], limit=2) == ["One.", "Two."]
    assert clean_list("not a list") == []
