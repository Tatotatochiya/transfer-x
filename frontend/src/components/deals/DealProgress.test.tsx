import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";
import DealProgress from "./DealProgress";
import type { Deal } from "../../types/api";

const deal = (over: Partial<Deal> = {}) => ({
  id: "d", stage: "PERSONAL_TERMS", status: "IN_PROGRESS", agreed_fee: 13_800_000,
  commission_agent_id: "a", agent: { display_name: "Sofia Reyes" }, player: { name: "A. Garnacho" },
  buyer_club: { name: "Fulham" }, personal_terms: null, paperwork: [], completed_at: null, ...over,
}) as unknown as Deal;

/** The labelled row (the phone's is hidden from assistive tech, but in the page here). */
const row = () => within(screen.getByRole("list")).getAllByRole("listitem");

describe("DealProgress", () => {
  it("is blue on your move, with the step said in words", () => {
    render(<DealProgress deal={deal()} negotiation={null} yourMove />);
    expect(screen.getByText(/^Step 3 of 6:/)).toHaveTextContent("Step 3 of 6: Personal terms, your move");
    const [agreement, , terms, paperwork] = row();
    expect(agreement).toHaveClass("bg-step-done-bg", "step-shape-first");
    expect(agreement).toHaveTextContent("Agreement, done");
    expect(terms).toHaveClass("bg-step-now-bg");
    expect(terms).toHaveAttribute("aria-current", "step");
    expect(terms).toHaveTextContent("now, your move");
    expect(paperwork).toHaveClass("bg-step-next-bg");
  });

  it("is dark grey when it's someone else's move", () => {
    render(<DealProgress deal={deal()} negotiation={null} yourMove={false} />);
    expect(screen.getByText(/^Step 3 of 6:/)).toHaveTextContent(/Personal terms$/);
    expect(row()[2]).toHaveClass("bg-step-wait-bg");
  });

  it("says Done at the end, and can be the line alone", () => {
    const { unmount } = render(<DealProgress deal={deal({ status: "COMPLETED", stage: "COMPLETED" })} negotiation={null} yourMove={false} />);
    expect(screen.getByText("Done")).toBeInTheDocument();
    unmount();
    render(<DealProgress deal={deal()} negotiation={null} yourMove lineOnly />);
    expect(screen.getByText(/^Step 3 of 6:/)).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("greys every step once the deal has collapsed", () => {
    render(<DealProgress deal={deal({ status: "COLLAPSED" })} negotiation={null} yourMove={false} />);
    expect(screen.getAllByText("Collapsed at personal terms")).toHaveLength(2);
    row().forEach((li) => {
      expect(li).toHaveClass("bg-step-next-bg");
      expect(li).not.toHaveAttribute("aria-current");
    });
  });
});
