"""Clubs that rarely sell to each other, by API-Football team id (names
change; ids don't). A draft for staff to correct: docs/feature_spec/
deal-feasibility.md, D2. Arsenal and Chelsea are left out on purpose, because
players often move between them."""

RIVALS: frozenset[frozenset[str]] = frozenset(frozenset(p) for p in (
    ("42", "47"),    # Arsenal, Tottenham
    ("40", "45"),    # Liverpool, Everton
    ("40", "33"),    # Liverpool, Manchester United
    ("50", "33"),    # Manchester City, Manchester United
    ("63", "33"),    # Leeds, Manchester United
    ("34", "746"),   # Newcastle, Sunderland
    ("49", "47"),    # Chelsea, Tottenham
    ("48", "47"),    # West Ham, Tottenham
    ("51", "52"),    # Brighton, Crystal Palace
    ("66", "54"),    # Aston Villa, Birmingham
    ("65", "69"),    # Nottingham Forest, Derby
    ("57", "71"),    # Ipswich, Norwich
    ("39", "60"),    # Wolves, West Brom
    ("44", "67"),    # Burnley, Blackburn
    ("48", "58"),    # West Ham, Millwall
))


def are_rivals(a: str | None, b: str | None) -> bool:
    return a is not None and b is not None and frozenset((a, b)) in RIVALS
