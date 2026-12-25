import type { ReactNode } from "react";

import type { FairValueSignal } from "../../types/api";
import { modelGap } from "../../lib/modelGap";
import type { SituationPanel } from "../../lib/playerSituation";
import { formatCompact } from "../../lib/utils";
import StatusCardShell, { type StatusCardTone } from "../transfer/StatusCardShell";
import TimeTag, { Tag } from "../ui/TimeTag";

type Model = Pick<FairValueSignal, "fair_value" | "confidence"> | null;

const Line = ({ children }: { children: ReactNode }) => <p className="mt-0.5 text-body text-text-secondary">{children}</p>;

/** "5.7% over model", or in full "161% over his model value of £11.9M", in the colour of who it favours. */
function Gap({ amount, model, side, full = false }: { amount: number; model: NonNullable<Model>; side: "buyer" | "seller"; full?: boolean }) {
  const value = Number(model.fair_value);
  if (!(value > 0)) return null;
  const pct = ((amount - value) / value) * 100;
  const gap = modelGap(pct, side, model.confidence);
  const { short } = modelGap(pct, side);
  return (
    <span className={`font-semibold ${gap.colour}`}>
      {full
        ? `${short === "the same" ? "The same as" : short} his model value of ${formatCompact(value)}${model.confidence === "LOW" ? ", low confidence" : ""}`
        : gap.text}
    </span>
  );
}

interface Words {
  tone: StatusCardTone;
  overline: string;
  tag?: ReactNode;
  headline: string;
  body?: ReactNode;
}

function words(panel: SituationPanel, model: Model): Words {
  switch (panel.kind) {
    case "bids": {
      const { count, yourMove, deadline, best, only } = panel.bids;
      const move = yourMove > 0;
      const base = {
        tone: (move && panel.canAnswer ? "you" : "wait") as StatusCardTone,
        overline: move ? (panel.canAnswer ? "Your move" : "Your club's move")
          : only ? `Waiting on ${only.club ?? "the buying club"}` : `Waiting on ${count} clubs`,
        tag: move && deadline ? <TimeTag at={deadline} yours={panel.canAnswer} first={count > 1} /> : undefined,
      };
      if (only) {
        const [who, have, want] = only.club ? [only.club, "have", "want"] : ["An undisclosed club", "has", "wants"];
        return {
          ...base,
          headline: only.loan ? `${who} ${want} him on loan` : only.amount ? `${who} ${have} bid ${only.amount} for him` : `${who} ${have} made an offer for him`,
          body: (
            <>
              {only.loan && only.amount && <Line>{only.amount}.</Line>}
              {only.asked && <Line>You asked for {only.asked}.</Line>}
              {best && model && <Line><Gap amount={best.amount} model={model} side="seller" full />.</Line>}
            </>
          ),
        };
      }
      return {
        ...base,
        headline: `${count} clubs have bid for him`,
        body: best && (
          <Line>
            Best is {formatCompact(best.amount)}{best.club && ` from ${best.club}`}
            {model && <>, <Gap amount={best.amount} model={model} side="seller" /></>}.
          </Line>
        ),
      };
    }
    case "my-offer": {
      const { offer } = panel;
      if (!offer.isMyTurn) {
        return {
          tone: "wait", overline: `Waiting on ${offer.otherName}`,
          headline: offer.isLoan ? `${offer.otherName} are considering your loan offer` : `${offer.otherName} are considering your ${offer.amount} offer`,
        };
      }
      return {
        tone: "you", overline: "Your move",
        tag: offer.expiresAt ? <TimeTag at={offer.expiresAt} /> : undefined,
        headline: offer.isLoan ? `${offer.otherName} countered your loan offer` : `${offer.otherName} want ${offer.amount}`,
        body: offer.isLoan ? <Line>On the table: {offer.amount}.</Line> : offer.yours && <Line>You offered {offer.yours}.</Line>,
      };
    }
    case "their-talks":
      return {
        tone: "info", overline: "For your information",
        headline: panel.club ? `${panel.club} are in pre-contract talks with him` : "Another club is in pre-contract talks with him",
        body: <Line>You can still sell him until he agrees terms.</Line>,
      };
    case "your-talks":
      return {
        tone: "info", overline: "Talks open", headline: "You're in talks with him",
        body: <Line>Other clubs can still approach him until he agrees terms.</Line>,
      };
    case "listed": {
      const club = panel.club ?? "His club";
      const are = panel.club ? "are" : "is";
      if (panel.loanOnly) {
        return { tone: "you", overline: "You can take him on loan", tag: <Tag tone="act">For loan</Tag>, headline: `${club} ${are} open to loan offers` };
      }
      return {
        tone: "you", overline: "You can buy him", tag: <Tag tone="act">For sale</Tag>,
        headline: panel.asking != null ? `${club} ${are} asking ${formatCompact(panel.asking)}` : `${club} ${are} open to offers`,
        body: model && (panel.asking != null
          ? <Line><Gap amount={panel.asking} model={model} side="buyer" full />.</Line>
          : <Line>His model value is {formatCompact(Number(model.fair_value))}.</Line>),
      };
    }
  }
}

/**
 * What's happening with this player, under his header (app-refresh 8.1): bids
 * for him, your offer, talks, or that you can buy him. `playerSituation`
 * picks which. `actions` are the page's own buttons, from 1024px; below that
 * they're in the bar at the bottom.
 */
export default function PlayerStatusPanel({ panel, model, actions }: { panel: SituationPanel; model: Model; actions?: ReactNode }) {
  return <StatusCardShell {...words(panel, model)} headlineId="player-status-headline" actions={actions} />;
}
