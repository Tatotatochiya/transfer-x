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

describe("TransferRow compact", () => {
  it("puts the name and position on one line, the party under, and no due column", () => {
    const { container } = renderWithProviders(
      <TransferRow card={card()} side="BOTH" stageLabel="Personal terms" layout="compact" />,
    );
    const name = screen.getByText("R. Gravenberch");
    // Name and position share one line: the same parent, position after the name.
    expect(name.parentElement).toContainElement(screen.getByText("MID"));
    expect(name.nextElementSibling).toHaveTextContent("MID");
    expect(screen.getByText("BUY")).toBeInTheDocument();
    expect(screen.getByText(/Liverpool/)).toBeInTheDocument();
    expect(screen.getByText("Agent commission")).toHaveClass("text-danger-text");
    // No due column: no "—" placeholder, and five grid columns.
    expect(container.textContent).not.toContain("—");
    expect(container.querySelector("a")?.className).toContain("grid-cols-[36px_minmax(0,1fr)_200px_80px_16px]");
    expect(screen.getByText("Escalated")).toBeInTheDocument();
  });

  it("shows the time left after the party, and hides badges when asked", () => {
    const soon = new Date(Date.now() + 2 * 24 * 3600 * 1000).toISOString();
    renderWithProviders(
      <TransferRow card={card({ deadline: soon })} side="BOTH" stageLabel="Personal terms" layout="compact" badges={false} />,
    );
    expect(screen.getByText("BUY")).toBeInTheDocument();
    expect(screen.getByText(/Liverpool/)).toBeInTheDocument();
    expect(screen.getByText(/left/)).toBeInTheDocument();
    expect(screen.queryByText("Escalated")).toBeNull();
  });

  it("leaves the board's layouts as they were", () => {
    renderWithProviders(<TransferRow card={card()} side="BOTH" stageLabel="Personal terms" layout="tablet" />);
    expect(screen.getByText("—")).toBeInTheDocument(); // tablet keeps its due column
    expect(screen.getByText("Escalated")).toBeInTheDocument();
  });
});
