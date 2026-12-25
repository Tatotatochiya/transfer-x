import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import ForYouCard from "./ForYouCard";

const ai = vi.hoisted(() => ({ available: false }));
vi.mock("../../hooks/useAssistant", () => ({ useAIStatus: () => ({ data: { available: ai.available } }) }));
vi.mock("../ai/Assistant", () => ({ BriefingCard: () => <p>The briefing panel</p> }));
vi.mock("../ai/ScoutReportPanel", () => ({ ScoutReportPanel: () => <p>The scout report panel</p> }));

const hit = (name: string, price: number | null = 31_000_000) => ({
  player_id: name, player_name: name, position: "FWD", shortlist_name: "Wingers", sale_id: `s-${name}`,
  sale_type: "OPEN_TO_OFFERS", asking_price: price, deadline: null,
});

describe("ForYouCard", () => {
  beforeEach(() => { ai.available = false; });

  it("is hidden with no hits and no AI", () => {
    const { container } = renderWithProviders(<ForYouCard hits={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("lists a shortlisted player now listed, one on a phone, then +N more", () => {
    renderWithProviders(<ForYouCard hits={[hit("A. Garnacho"), hit("B. Other", null)]} />);
    expect(screen.getByRole("link", { name: /A\. Garnacho.*On your Wingers shortlist, now listed.*£31M.*For sale/ }))
      .toHaveAttribute("href", "/sales/s-A. Garnacho");
    expect(screen.queryByText("B. Other")).toBeNull();
    expect(screen.getByRole("link", { name: "Shortlists (1 more)" })).toHaveAttribute("href", "/scouting/shortlists");
    expect(screen.queryByText("Written by AI")).toBeNull();
  });

  it("with AI and no hits: says so, and the two AI buttons open their sheets", async () => {
    ai.available = true;
    renderWithProviders(<ForYouCard hits={[]} />);
    expect(screen.getByText("Nothing new from your shortlists.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Today’s briefing" }));
    expect(screen.getByText("The briefing panel")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Close" })[0]);
    await userEvent.click(screen.getByRole("button", { name: "Scout report" }));
    expect(screen.getByText("The scout report panel")).toBeInTheDocument();
  });
});
