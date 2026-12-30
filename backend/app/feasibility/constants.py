"""Every tunable of "Can we sign him?" in one place. The reasoning is in
docs/feature_spec/deal-feasibility.md; change both together."""

WEIGHTS = {"availability": 25, "importance": 20, "pull": 20, "rivalry": 15, "affordability": 15, "timing": 5}
# Less than this share of the weight known and there's no band.
MIN_KNOWN = 0.60
# Lowest score for each band, best first; below the last is VERY_UNLIKELY.
BAND_FLOORS = ((70, "FEASIBLE"), (45, "CHALLENGING"), (25, "UNLIKELY"))

# Straight lines between (input, score) points; flat beyond the ends.
CONTRACT_YEARS = ((0, 1.0), (0.5, 0.9), (1, 0.7), (2, 0.4), (3, 0.2), (4, 0.1))
MINUTES_SHARE = ((0.25, 1.0), (0.50, 0.6), (0.70, 0.35), (0.85, 0.1))
LEVEL_GAP = ((-0.2, 0.0), (0.0, 0.5), (0.2, 1.0))
COST_TO_BUDGET = ((0.5, 1.0), (1.0, 0.4), (1.25, 0.0))

RIVAL, SAME_LEAGUE, OTHER_LEAGUE = 0.0, 0.6, 1.0
LISTED_IMPORTANCE = 0.7     # at least, when his club has listed him
FRINGE_SHARE = 0.35         # under this he may move for minutes...
FRINGE_PULL = 0.4           # ...so our pull is at least this
DEPTH_STEP = 0.1            # added with cover in his position, taken off with none
DEPTH_COVER = 3
STARTER_SHARE = 0.70        # a regular starter
STARTER_MID_SEASON = 0.3
OPEN_CONTRACT_YEARS = 1     # under this he may leave without being listed

REGULAR_MINUTES = 900       # league minutes that make a teammate a regular
REGULAR_MIN_MATCHES = 15    # before this many matches, last season counts too
MIN_MATCHES = 5             # fewer matches available to him than this: use last season

# Lost his place: from at least this many minutes a league match to at most
# that, over his club's last few he was available for.
PLACE_BEFORE = 60
PLACE_NOW = 30
PLACE_MATCHES = 5
PLACE_MIN_EARLIER = 5       # matches needed before those, to know he was a regular
PLACE_FRESH_DAYS = 45       # say nothing when the latest match is older than this

# Added to the league's coefficient for the season's European competition.
EUROPE = {"2": (0.20, "Champions League"), "3": (0.10, "Europa League"), "848": (0.05, "Conference League")}
# A window opening in one of these months is between seasons.
SUMMER_MONTHS = frozenset({5, 6, 7, 8})
# /injuries reasons that aren't an injury or a ban: he was left out.
NOT_MISSED = frozenset({"inactive", "rest", "coach's decision"})

BATCH_MAX = 50
