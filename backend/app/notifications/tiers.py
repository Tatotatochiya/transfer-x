"""Which notification types reach a phone, and how (mobile notifications §2).

Every type is in exactly one tier. The map lives in code rather than the
database so it can change without a migration; a test fails if a new
`NotificationType` is added without a tier.

- YOUR_MOVE: pushed straight away with sound, and the only tier that counts
  towards the app badge and may break through quiet hours.
- HEADS_UP: pushed straight away, silent.
- FYI: never pushed. It stays in the in-app list and is counted in the
  morning summary.
"""
import enum

from app.notifications.models import NotificationType as T


class Tier(str, enum.Enum):
    YOUR_MOVE = "YOUR_MOVE"
    HEADS_UP = "HEADS_UP"
    FYI = "FYI"


_YOUR_MOVE = {
    T.OFFER_RECEIVED, T.OFFER_COUNTERED, T.APPROVAL_REQUESTED, T.DEAL_PERSONAL_TERMS_SENT,
    T.DEAL_AGENT_INVITED, T.MOVE_REMINDER, T.MOVE_ESCALATED, T.HELD_ACTION_FAILED,
    T.DEAL_CANCELLATION_REQUESTED,
}

_HEADS_UP = {
    T.OFFER_EXPIRING, T.OFFER_MESSAGE, T.OFFER_COMPETITION,
    T.NEGOTIATION_MESSAGE, T.ENQUIRY_RECEIVED, T.ENQUIRY_REPLIED, T.OFFER_ACCEPTED, T.OFFER_REJECTED,
    T.DEAL_COMPLETED, T.DEAL_COLLAPSED, T.DEAL_PAPERWORK, T.PERSONAL_TERMS_DECISION, T.APPROVAL_DECIDED,
    T.DEAL_SLA_BREACHED, T.DEAL_EXPIRING, T.SALE_REOPENED, T.INSTALMENT_DUE,
    T.RELEASE_CLAUSE_TRIGGERED, T.LOAN_RECALLED, T.LITE_QUESTION, T.REGISTRATION_UPDATED,
    T.DEADLINE_DAY, T.REAL_WORLD_MOVES, T.MOVE_STALLED, T.PRE_CONTRACT_NOTICE,
}

# DAILY_DIGEST is a preference rather than a notification anyone receives;
# it switches the digest email and the morning summary push (§6.2).
_FYI = {
    T.OFFER_WITHDRAWN, T.DEAL_SELL_ON,
    T.DEAL_CLAUSE_TRIGGERED, T.PLAYER_AVAILABLE, T.SYSTEM_BROADCAST,
    T.VERIFICATION_APPROVED, T.VERIFICATION_REJECTED, T.REPRESENTATION_STARTED, T.REPRESENTATION_REVOKED,
    T.REPRESENTATION_EXPIRED, T.CLIENT_ALERT, T.STAFF_INVITATION, T.LOAN_STARTED,
    T.LOAN_ENDING_SOON, T.LOAN_ENDED, T.LOAN_CONVERTED, T.DAILY_DIGEST,
}

# Auction notifications. Auctions are retired (ADR 0011), so nothing sends
# these any more; old ones still read in the list. Never pushed, and left out
# of the settings.
RETIRED = {T.OUTBID, T.AUCTION_ENDING, T.AUCTION_BID_RECEIVED, T.AUCTION_BID_ACCEPTED}
_FYI |= RETIRED

TIERS: dict[T, Tier] = {
    **{t: Tier.YOUR_MOVE for t in _YOUR_MOVE},
    **{t: Tier.HEADS_UP for t in _HEADS_UP},
    **{t: Tier.FYI for t in _FYI},
}


def tier_of(type_: T) -> Tier:
    return TIERS[type_]


# The notifications page's category filter: every type in exactly one. The
# keys are the page's ?category= values.
CATEGORIES: dict[str, set[T]] = {
    "offers": {T.OFFER_RECEIVED, T.OFFER_ACCEPTED, T.OFFER_REJECTED, T.OFFER_COUNTERED, T.OFFER_WITHDRAWN,
               T.OFFER_EXPIRING, T.OFFER_MESSAGE, T.OFFER_COMPETITION, T.ENQUIRY_RECEIVED, T.ENQUIRY_REPLIED, T.SALE_REOPENED,
               T.RELEASE_CLAUSE_TRIGGERED, T.HELD_ACTION_FAILED} | RETIRED,
    "deals": {T.DEAL_COMPLETED, T.DEAL_COLLAPSED, T.DEAL_PERSONAL_TERMS_SENT, T.PERSONAL_TERMS_DECISION,
              T.DEAL_PAPERWORK, T.DEAL_SLA_BREACHED, T.DEAL_EXPIRING, T.INSTALMENT_DUE, T.DEAL_CLAUSE_TRIGGERED, T.DEAL_SELL_ON,
              T.NEGOTIATION_MESSAGE, T.DEAL_AGENT_INVITED, T.PRE_CONTRACT_NOTICE,
              T.DEAL_CANCELLATION_REQUESTED},
    "reminders": {T.MOVE_REMINDER, T.MOVE_ESCALATED, T.MOVE_STALLED},
    "loans": {T.LOAN_STARTED, T.LOAN_ENDING_SOON, T.LOAN_ENDED, T.LOAN_RECALLED, T.LOAN_CONVERTED},
    "squad": {T.REAL_WORLD_MOVES, T.REGISTRATION_UPDATED, T.PLAYER_AVAILABLE, T.DEADLINE_DAY, T.CLIENT_ALERT,
              T.REPRESENTATION_STARTED, T.REPRESENTATION_REVOKED, T.REPRESENTATION_EXPIRED},
    "team": {T.STAFF_INVITATION, T.APPROVAL_REQUESTED, T.APPROVAL_DECIDED, T.LITE_QUESTION,
             T.VERIFICATION_APPROVED, T.VERIFICATION_REJECTED, T.DAILY_DIGEST, T.SYSTEM_BROADCAST},
}


# What the lock screen says when the user hides amounts (review decision 1).
# No figures, no club names, no message text: only what kind of thing
# happened. The details are one tap away, behind the phone's lock.
HIDDEN_TITLES: dict[T, str] = {
    T.OFFER_RECEIVED: "New offer received",
    T.HELD_ACTION_FAILED: "An action couldn't be sent",
    T.PRE_CONTRACT_NOTICE: "Pre-contract talks opened",
    T.DEAL_CANCELLATION_REQUESTED: "A club asks to cancel a transfer",
    T.OFFER_COUNTERED: "Your offer was countered",
    T.APPROVAL_REQUESTED: "An approval needs you",
    T.DEAL_PERSONAL_TERMS_SENT: "Personal terms to review",
    T.MOVE_REMINDER: "A transfer is waiting on you",
    T.MOVE_ESCALATED: "A transfer is still waiting on you",
    T.MOVE_STALLED: "A transfer is stuck",
    T.OUTBID: "You've been outbid",
    T.OFFER_EXPIRING: "An offer is expiring soon",
    T.OFFER_COMPETITION: "Your place among the offers changed",
    T.AUCTION_ENDING: "An auction is ending soon",
    T.AUCTION_BID_RECEIVED: "New bid on your auction",
    T.OFFER_MESSAGE: "New message on an offer",
    T.NEGOTIATION_MESSAGE: "New message in a negotiation",
    T.ENQUIRY_RECEIVED: "New enquiry",
    T.ENQUIRY_REPLIED: "Reply to your enquiry",
    T.OFFER_ACCEPTED: "Your offer was accepted",
    T.OFFER_REJECTED: "Your offer was turned down",
    T.AUCTION_BID_ACCEPTED: "Your bid was accepted",
    T.DEAL_COLLAPSED: "A deal has collapsed",
    T.DEAL_SLA_BREACHED: "A deal is overdue",
    T.DEAL_EXPIRING: "A deal collapses soon unless it completes",
    T.SALE_REOPENED: "A sale has reopened",
    T.INSTALMENT_DUE: "An instalment is due",
    T.RELEASE_CLAUSE_TRIGGERED: "A release clause was triggered",
    T.LOAN_RECALLED: "A loan was recalled",
    T.LITE_QUESTION: "A colleague asked you something",
    T.REGISTRATION_UPDATED: "A player's registration changed",
    T.DEADLINE_DAY: "The transfer window closes soon",
    T.REAL_WORLD_MOVES: "Players of yours moved in real life",
}
HIDDEN_BODY = "Open TransferEx to see the details."


def hidden_title(type_: T) -> str:
    return HIDDEN_TITLES.get(type_, "New notification")
