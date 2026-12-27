---
title: "ADR 0008: One Conversation Per Transfer, Read Across the Existing Message Stores"
last_updated: 2026-12-26
status: Accepted
owner: "TODO — assign a Technical Owner"
---

# ADR 0008: One Conversation Per Transfer, Read Across the Existing Message Stores

## Context

Phase 3 of the [Q4 plan](../../feature_spec/phased-plan-2026-q4/README.md) gives each transfer one conversation ([product ADR 0008](../../product/decisions/0008-transfers-board-one-way-to-buy-lite-decides.md)). Its messages lived in four stores, each with its own rules:

| Store | Who reads it | Masking |
|---|---|---|
| `enquiry_messages` | both clubs | anonymous asking club masked |
| `offer_messages` | both clubs | anonymous buyer masked until acceptance ([ADR 0004](./0004-anonymous-buyer-masked-server-side.md)) |
| `deal_comments` | SHARED: both clubs, agent, player; BUYER_ONLY / SELLER_ONLY: one club | none (accepted) |
| `negotiation_messages` | CLUB_SIDE: the buying club and the agent; PLAYER_SIDE: agent and player | none |

The plan said existing messages would move into one table.

## Decision

The conversation is **read across the four stores**, not copied into a new one (`backend/app/conversation`).

- A transfer is the enquiries, offers and deals between the same two clubs about the same player.
- `GET /conversation?offer_id|deal_id|enquiry_id` merges their messages in time order. Each store's own visibility and masking rules filter them. Each message carries its audience: both clubs, everyone on the deal, only your club, or the buying club and the agent.
- `POST /conversation` writes through the store that owns the audience right now: the open offer's or enquiry's messages before a deal; the deal room (shared or private) or the agent's club thread after it. Each store's own notifications, audit and permission checks therefore run unchanged.
- The agent–player thread (PLAYER_SIDE) never appears to clubs.

## Why not one table now

- **Confidentiality.** A copy would have to re-implement four sets of visibility and masking rules. Any slip leaks an anonymous buyer or a club's private note. Reading through each store's own rules can't drift from them.
- **Behaviour.** Writes go through the existing paths, so notifications, pushes, audit and the AI-draft tracking on the old pages keep working with nothing to dual-write.
- **Nothing to migrate.** The old pages keep working while the board ships alongside them (product ADR 0008, decision 4).

## Consequences

- Storage consolidates when the old pages are retired: one table, the four stores migrated into it, and the conversation module reading from it. The API (`/conversation`) doesn't change when that happens.
- Private notes exist only once there's a deal (the deal room's club-only channel). A private note before a deal needs the consolidated table.
- Agents and players keep their existing views (the deal room and the negotiation threads) for now.

## Update, 2026-10-04: one panel everywhere; storage stays

The classic list pages are retired (product ADR 0008). The conversation panel is now the only place clubs write about a transfer:
- the offer page (with the offer's events between the messages);
- the enquiry page;
- the deal room, where the clubs' separate Messages tab is gone;
- the board card.

The panel picks the matching AI draft (an offer note, an enquiry reply, a deal message), and supports @mentions on deal messages everyone can read, never on a club-only note. `GET /conversation` returns the live offer, enquiry and deal for that.

Agents and players keep the deal room's message view and the negotiation threads. Each still shows them only what they may read.

**The four stores are not merged** (decided 2026-10-04): the panel gives people one place to talk, and the stores keep enforcing their own visibility and masking. Merge them only when a feature needs it, for example private notes before a deal.

## Update, 2026-12-26: hidden buyers, the agent thread, and alerts

- **A hidden buyer has two conversations.** Merging what a club said by name with its anonymous offer named it to the seller. Until a deal, the anonymous messages and the named ones are read apart, by both clubs, so a reply never lands where the other club isn't looking (`_side_of`). `conversation_reads.anonymous` keeps their read marks apart too.
- **The agent's club thread is the buying club's only.** The conversation used to show it to the selling club, against the thread's own rule.
- **Every deal message alerts whoever it's for** (`deals/room_service.comment_readers`), not only the people it mentions.

## Update, 2026-12-26: the Messages page

- **The list uses the same code as an open conversation.** `GET /conversations` loads the club's enquiries, offers and deals, groups them with `_side_of`, and reads their messages through `messages_for`, which `GET /conversation` uses too. There is one place that decides who may read what, so the list can't show more than the conversation does. A hidden buyer is a row of its own, without the club's id or crest.
- **It's worked out on each request**, in about twenty queries (10 to 25 ms on the local copy; plus a few for each person outside the club who wrote on a deal) however many conversations there are, but it reads all of the club's messages. That suits the volumes now; a club with thousands would need the last message and unread count stored. The page lists the 500 most recent, and searches and filters those in the browser.
- **Marking a conversation read also marks its message alerts read**, but not other news sent under the same alert types (a counter taken back): message alerts are the ones with a Reply button.

## Update, 2026-12-26: authors, closing, notes and emails

- **Messages record a person as well as a club** (`sender_user_id` on enquiry and offer messages, `author_club_id` on deal comments). The API sends `mine` (you wrote it) and `ours` (your club did) and an author's name. A colleague's name goes to their own club only. Messages from before migration 0137 say "Your club".
- **Closing an enquiry can give a hidden buyer away.** If a named enquiry closed just as an anonymous offer arrived, the seller would know who sent it. `enquiries/service.close_for_offer` closes only an enquiry with the same anonymity; the rest wait until the offer is accepted, which names the buyer.
- **Deal notes were a fifth store** that everyone on the deal could read, so they are now shared deal comments, written for a club with no person.
- **An email about messages is worked out when it's sent**, from the conversation itself, so it follows the same rules on who may read what. It leaves out the text and the club: an inbox is less private than the app. Agents and players aren't emailed, because some demo agents have addresses that look like real companies'.

## Update, 2026-12-27: agents, players, colleagues and selling clubs

- **Agents and players read through the same module** (`conversation/representatives.py`), with their own audiences, and labels worded from their side. It reads only shared deal comments and the threads of `agents/negotiation_messages.py`: never an enquiry, an offer message or a club's note. An agent's conversation is limited to deals they're on, and to their own negotiation.
- **Questions between colleagues are a store of their own** (`team_questions` and its people and messages, `conversation/questions.py`), not club notes: only the person who asked and those asked can read one, and only while they're at the club. They share the endpoints and the page, not the transfer rules.
- **A selling club's approach is an enquiry** with `started_by_owner`, `from_club` still being the possible buyer. So masking, whose move it is, reminders and closing by an offer needed no second version. The check for one already open looks only at named ones. Refusing because of an anonymous one would tell the seller who the hidden club is.
