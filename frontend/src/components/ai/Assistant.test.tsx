import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useAuthStore } from "../../store/auth";
import { renderWithProviders } from "../../test/utils";
import type { Offer } from "../../types/api";
import { BriefingCard, OfferAdvisor, PotentialBuyersPanel } from "./Assistant";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const answers: Record<string, unknown> = {
  "/ai/status": { available: true },
  "/ai/potential-buyers/p1": { summary: null, clubs: [{ club_id: "c1", club: "Leeds", figures: [
    { label: "midfielders", value: 3, kind: "number" }, { label: "out of contract within a year", value: 2, kind: "number" }] }] },
  "/ai/briefing": { headline: "Three items await you, the first due 1 January.", focus: "Answer Tottenham's £10m offer.", points: ["Sign the Bogle agreement."],
    figures: [{ label: "Transfer budget left", value: 223_700_000, kind: "money" }], waiting_count: 3, cached: false },
};

const advice = {
  summary: "You sent a £10m offer.", recommendation: "wait", suggested_terms: null, reasons: [], watch_outs: [], checks: [], cached: false,
  figures: [{ label: "Fair value", value: 12_900_000, kind: "money", note: "the fee is 22.5% below" }], facts: {},
};
const offer = { id: "o1", last_action_at: "2026-12-26T10:00:00Z", sale_id: null } as unknown as Offer;

describe("assistant panels", () => {
  beforeEach(() => {
    useAuthStore.setState({ accessToken: "t" });
    api.get.mockReset().mockImplementation((url: string) => Promise.resolve({ data: answers[url] }));
  });

  it("Who might want him is counted, so it doesn't say an AI wrote it", async () => {
    renderWithProviders(<PotentialBuyersPanel player={{ id: "p1", name: "J. Bogle" }} />);
    await userEvent.click(screen.getByRole("button", { name: "Find clubs" }));
    expect((await screen.findByRole("link", { name: "Leeds" })).closest("li")).toHaveTextContent("LeedsAsk them3 midfielders2 out of contract within a year");
    expect(screen.queryByText(/written by AI/)).toBeNull();
  });

  it("The briefing says it's written by AI, with its figures in bold", async () => {
    renderWithProviders(<BriefingCard />);
    await userEvent.click(await screen.findByRole("button", { name: "Brief me" }));
    expect(await screen.findByText("£10M")).toHaveClass("font-semibold");
    expect(screen.getByText("£223.7M")).toBeInTheDocument();
    expect(screen.getByText(/written by AI/)).toBeInTheDocument();
  });

  it.each([[false, 0], [undefined, 1]])("The advisor says it's written by AI only when it is (%s)", async (written_by_ai, times) => {
    answers["/ai/offers/o1/advice"] = { ...advice, written_by_ai };
    renderWithProviders(<OfferAdvisor offer={offer} canCounter={false} onUseTerms={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: "What should we do?" }));
    expect(await screen.findByText("£12.9M")).toBeInTheDocument();
    expect(screen.getByText("the fee is 22.5% below")).toBeInTheDocument();
    expect(screen.queryAllByText(/written by AI/)).toHaveLength(times);
  });
});
