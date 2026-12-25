import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import TransferRow from "./TransferRow";
import type { BoardCard } from "./types";

const card = (over: Partial<BoardCard> = {}): BoardCard => ({
  key: "BUYING:p1", side: "BUYING", column: "personal_terms", kind: "deal", entity_id: "d1", player_id: "p1",
  player_name: "R. Gravenberch", player_position: "MID", player_photo_url: null, counterparty: "Liverpool",
  amount: "13800000", detail: "Agent commission", whose_move: "your", deadline: null, link: "/deals/d1",
  updated_at: "2026-11-30T10:00:00Z", chased: "ESCALATED", others: 0, ...over,
});

describe("TransferRow", () => {
  it("tags the time on your move only; someone else's is plain text", () => {
    const at = new Date(Date.now() + 5 * 3600 * 1000 + 60_000).toISOString();
    const { unmount } = renderWithProviders(<TransferRow card={card({ deadline: at })} side="BOTH" stageLabel="Personal terms" layout="tablet" />);
    expect(screen.getByText("5h left")).toHaveClass("bg-tag-urgent-bg");
    unmount();
    renderWithProviders(<TransferRow card={card({ deadline: at, whose_move: "their" })} side="BOTH" stageLabel="Personal terms" layout="tablet" />);
    expect(screen.getByText("5h left")).toHaveClass("text-text-muted");
    expect(screen.getByRole("link")).toHaveAccessibleName(/Buying from Liverpool, .*5h left/);
  });

  it("keeps a due column and the badges on tablets", () => {
    renderWithProviders(<TransferRow card={card()} side="BOTH" stageLabel="Personal terms" layout="tablet" />);
    expect(screen.getByText("—")).toBeInTheDocument();
    expect(screen.getByText("Escalated")).toBeInTheDocument();
  });
});
