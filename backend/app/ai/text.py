"""What every AI answer goes through before anyone reads it.

The model writes words; TransferEx owns the figures (ADR 0006). So amounts and
percentages that aren't in the facts are dropped, a claim that a fee is inside
a range it isn't in is dropped, and text is cut to length and cleaned of
markdown and raw dates. The page then sets the figures in bold (AIText.tsx)
and shows the main ones beside the words (`figure`).
"""
import re
from datetime import date

MONEY = re.compile(r"[£€$]\s?(\d[\d,]*(?:\.\d+)?)\s?(million|billion|thousand|bn|m|k)?(?![a-z])", re.IGNORECASE)
_BARE_MONEY = re.compile(r"\b(\d[\d,]*(?:\.\d+)?)\s?(million|billion|thousand|bn|m|k)\b", re.IGNORECASE)
_PERCENT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s?(?:%|per ?cent)", re.IGNORECASE)
_UNIT = {"m": 1e6, "million": 1e6, "k": 1e3, "thousand": 1e3, "bn": 1e9, "billion": 1e9}
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})(?:T[\d:.+Z-]+)?")
# A sentence ends at . ! or ?, but not after an initial: "C. Bradley".
_SENTENCES = re.compile(r"(?<=[.!?])(?<!\b\w\.)\s+")


def _amount(number: str, unit: str) -> float:
    return float(number.replace(",", "")) * _UNIT.get(unit.lower(), 1)


def sentences(text: str) -> list[str]:
    return [s for s in _SENTENCES.split(text.strip()) if s]


def figures_in(value) -> set[float]:
    """Every number in the facts, and every amount written in their text."""
    out: set[float] = set()
    if isinstance(value, bool):
        return out
    if isinstance(value, (int, float)):
        out.add(abs(float(value)))
    elif isinstance(value, str):
        out |= {_amount(n, u) for n, u in MONEY.findall(value) + _BARE_MONEY.findall(value)}
        out |= {float(n.replace(",", "")) for n in _PERCENT.findall(value)}
    elif isinstance(value, dict):
        for v in value.values():
            out |= figures_in(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            out |= figures_in(v)
    return out


def keep_known_figures(text: str, facts) -> str:
    """Drop any sentence quoting an amount or a percentage that isn't in the
    facts. Amounts may be rounded (£5.7m for 5,700,000), and a fraction may be
    written as a percentage (0.1 as 10%)."""
    known = [f for f in figures_in(facts) if f > 0]

    def amount_ok(number: str, unit: str) -> bool:
        v = _amount(number, unit)
        # "€10m" for 10.8m is fair rounding down; "£2m" for 2.9m isn't.
        step = _amount("1", unit) / 10 ** len(number.partition(".")[2])
        return any(abs(v - f) <= 0.05 * f or abs(v - f) < min(step, 0.1 * f) for f in known)

    def ok(sentence: str) -> bool:
        return all(amount_ok(*m) for m in MONEY.findall(sentence)) and all(
            v == 0 or any(abs(v - f) <= 0.6 or abs(v - 100 * f) <= 0.6 for f in known)
            for v in (float(n.replace(",", "")) for n in _PERCENT.findall(sentence)))

    return " ".join(s for s in sentences(text) if ok(s))


def respects_range(text: str, low: float | None, high: float | None) -> bool:
    """False when the text puts an amount inside a range it's outside of."""
    if not low or not high or not re.search(r"\b(inside|within|in)\b.{0,60}\brange\b", text, re.I):
        return True
    if re.search(r"\b(not|outside|above|below|over|under)\b", text, re.I):
        return True
    return all(low * 0.99 <= _amount(*m) <= high * 1.01 for m in MONEY.findall(text))


def tidy(text) -> str:
    """Plain words: no markdown, bullets, line breaks or raw dates."""
    text = str(text or "")
    text = re.sub(r"\*\*|__|`|^\s*[-•*#]+\s+", "", text, flags=re.M)

    def day(m) -> str:
        try:
            d = date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return m[0]
        return f"{d.day} {d.strftime('%b %Y')}"

    text = _ISO_DATE.sub(day, text)
    text = re.sub(r"\s?/\s?(wk|week|pw)\b", " a week", text)
    # One decimal, as the page writes amounts: £45.75m next to £45.8M reads as two figures.
    text = re.sub(r"([£€$]\d+\.\d{2,})(?=\s?(?:m|million|bn)\b)",
                  lambda m: m[1][0] + f"{float(m[1][1:]) + 1e-9:.1f}".removesuffix(".0"), text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def shorten(text: str, words: int) -> str:
    """At most about `words` words: whole sentences while they fit, else the
    first one, cut at a break in it."""
    out: list[str] = []
    for s in sentences(text):
        if out and len(" ".join([*out, s]).split()) > words:
            break
        out.append(s)
    short = " ".join(out)
    if len(short.split()) <= words:
        return short
    cut = " ".join(short.split()[:words])
    at = max(cut.rfind(b) for b in (" — ", " – ", "; ", ": ", ", so ", ", but ", ", and ", ", while ", ", which "))
    return cut[:at].rstrip(",;: ") + "." if at > len(cut) * 0.4 else short


def clean(text, facts=None, words: int = 40) -> str:
    """The three above, for one piece of text."""
    text = tidy(text)
    if facts is not None:
        text = keep_known_figures(text, facts)
    return shorten(text, words)


def clean_list(values, facts=None, *, words: int = 18, limit: int = 3) -> list[str]:
    if not isinstance(values, list):
        return []
    out: list[str] = []
    for v in values:
        t = clean(v, facts, words) if isinstance(v, str) else ""
        if t and t not in out:
            out.append(t)
    return out[:limit]


def figure(label: str, value, kind: str = "number", note: str | None = None) -> dict:
    """One key figure for the page to show beside the words. `kind` is how the
    page writes it: money, percent, date, number or text."""
    return {"label": label, "value": value, "kind": kind, **({"note": note} if note else {})}
