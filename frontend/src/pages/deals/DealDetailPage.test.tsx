import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";
import { renderWithProviders } from "../../test/utils";
import { useAuthStore } from "../../store/auth";
import DealDetailPage from "./DealDetailPage";
import type { FairValueSignal } from "../../types/api";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), defaults: { baseURL: "" } }));
vi.mock("../../lib/api", () => ({ default: api }));
const confirm = vi.hoisted(() => vi.fn());
vi.mock("../../context/ConfirmContext", () => ({ useConfirm: () => confirm, useAskReason: () => vi.fn() }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ addToast: vi.fn() }) }));
const canWrite = vi.hoisted(() => ({ value: true }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: () => canWrite.value }) }));
// The room's own components are tested elsewhere; here, only where they mount.
const mounts = vi.hoisted(() => ({ messages: 0 }));
vi.mock("../../components/conversation/ConversationPanel", () => ({
  default: () => { mounts.messages += 1; return <div data-conversation><p>MESSAGES</p><textarea aria-label="Message" /></div>; },
  useConversationUnread: () => 0,
}));
vi.mock("../../components/deals/DealDocuments", () => ({
  DealDocuments: () => <p>DOCUMENTS</p>,
}));
vi.mock("../../components/deals/DealTimeline", () => ({ default: () => <p>TIMELINE</p> }));
vi.mock("../../components/deals/TermsDiffSpine", () => ({ default: () => null }));

const steps = [
  { key: "agreement_buyer", owner: "buyer", label: "Buying club signs the transfer agreement", done: false },
  { key: "agreement_seller", owner: "seller", label: "Selling club signs the transfer agreement", done: true },
  { key: "medical", owner: "buyer", label: "Buying club records a passed medical", done: false },
  { key: "registration", owner: "buyer", label: "Buying club submits the registration", done: false },
];

function deal(over: Record<string, unknown> = {}) {
  return {
    id: "d1", offer_id: null, buyer_club_id: "b", seller_club_id: "s", player_id: "p", agreed_fee: 5_400_000,
    agreed_wage_weekly: null, status: "IN_PROGRESS", stage: "PAPERWORK", deal_type: "PERMANENT", paperwork: steps,
    agreement_signed_by_buyer_at: null, agreement_signed_by_seller_at: "2026-11-10T09:00:00Z", sla_deadline: null,
    clauses: [], instalments: [], personal_terms: null, medical_check: null, agent: null, commission_agent_id: null,
    agent_commission_pct: null, agent_commission_amount: null, commission_payer: null, sell_on_pct: null,
    signing_bonus: null, contract_length_years: null, is_auction_deal: false, completed_at: null,
    created_at: "2026-11-01T10:00:00Z", updated_at: "2026-11-10T10:00:00Z",
    buyer_club: { id: "b", name: "Meridian FC", crest_url: null }, seller_club: { id: "s", name: "Castlebrook", crest_url: null },
    player: { id: "p", name: "Bram Wouters", position: "MID" }, ...over,
  };
}

let current = deal();
function serve(url: string) {
  if (url === "/deals/d1") return { data: current };
  if (url === "/clubs/me") return { data: { id: "b", name: "Meridian FC" } };
  if (url === "/deals/d1/real-world") return { data: { hold: null, note: null, window: null, window_opens_at: null } };
  if (url.startsWith("/valuation/")) return { data: null };
  return { data: [] };
}

function Where() {
  const loc = useLocation();
  return <p data-testid="where">{loc.search}</p>;
}

function renderPage(path = "/deals/d1") {
  return renderWithProviders(
    <Routes><Route path="/deals/:id" element={<><DealDetailPage /><Where /></>} /></Routes>,
    { initialPath: path },
  );
}

function desktop(matches: boolean) {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches, media: query, onchange: null, addListener: vi.fn(), removeListener: vi.fn(),
    addEventListener: vi.fn(), removeEventListener: vi.fn(), dispatchEvent: vi.fn(),
  }));
}

describe("DealDetailPage, answer first", () => {
  beforeEach(() => {
    current = deal();
    canWrite.value = true;
    mounts.messages = 0;
    desktop(false);
    api.get.mockReset().mockImplementation((url: string) => Promise.resolve(serve(url)));
    api.post.mockReset().mockResolvedValue({ data: current });
    api.patch.mockReset().mockResolvedValue({ data: {} });
    confirm.mockReset().mockResolvedValue(true);
    useAuthStore.setState({ accessToken: "t", user: { id: "u", email: "sd@meridian.test", user_type: "CLUB", is_superuser: false } as never });
  });

  it("names the player as the page's heading, with none of the old blocks", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { level: 1, name: "Bram Wouters" })).toBeInTheDocument();
    expect(screen.queryByText(/Blocked on/)).not.toBeInTheDocument();
    expect(screen.queryByText("Next steps")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Actions" })).not.toBeInTheDocument();
  });

  it("signs the agreement from the status card, through the existing confirm", async () => {
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Mark the agreement signed" }));
    expect(confirm).toHaveBeenCalledWith(expect.objectContaining({ title: "Sign the transfer agreement" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/deals/d1/paperwork/sign-agreement"));
  });

  it("asks before completing the transfer (D9)", async () => {
    current = deal({ stage: "CONFIRMED", status: "PENDING_COMPLETION", paperwork: steps.map((s) => ({ ...s, done: true })) });
    confirm.mockResolvedValueOnce(false);
    renderPage();
    const complete = await screen.findByRole("button", { name: "Complete transfer" });
    await userEvent.click(complete);
    expect(confirm).toHaveBeenCalledWith(expect.objectContaining({ title: "Complete the transfer?" }));
    expect(api.post).not.toHaveBeenCalled();
    await userEvent.click(complete);
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/deals/d1/advance"));
  });

  it("below 1024px, the sections are tabs written to ?tab=", async () => {
    renderPage();
    const tabs = await screen.findByRole("tablist", { name: "Deal sections" });
    await userEvent.click(within(tabs).getByRole("tab", { name: "Messages" }));
    expect(screen.getByText("MESSAGES")).toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent("?tab=messages");
  });

  it("opens Documents from the link", async () => {
    renderPage("/deals/d1?tab=documents");
    expect(await screen.findByText("DOCUMENTS")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Documents" })).toHaveAttribute("aria-selected", "true");
  });

  it("from 1024px, messages sit in a rail and mount once", async () => {
    desktop(true);
    renderPage();
    const rail = await screen.findByRole("complementary", { name: "Messages and documents" });
    expect(within(rail).getByText("MESSAGES")).toBeInTheDocument();
    expect(screen.getAllByText("MESSAGES")).toHaveLength(1);
    const sections = screen.getByRole("tablist", { name: "Deal sections" });
    expect(within(sections).getAllByRole("tab").map((t) => t.textContent)).toEqual(["Terms", "Activity"]);
  });

  it("from 1024px, Message goes to the message box, from Documents too", async () => {
    desktop(true);
    current = deal({ paperwork: steps.map((s) => ({ ...s, done: s.owner === "buyer" })) });
    renderPage();
    const message = await screen.findByRole("button", { name: "Message Castlebrook" });
    await userEvent.click(message);
    await waitFor(() => expect(screen.getByLabelText("Message")).toHaveFocus());

    await userEvent.click(screen.getByRole("tab", { name: "Documents" }));
    expect(screen.queryByLabelText("Message")).toBeNull();
    await userEvent.click(message);
    await waitFor(() => expect(screen.getByLabelText("Message")).toHaveFocus());
  });

  it("collapse is in the More menu only, for a club that can write, and opens the dialog", async () => {
    renderPage();
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", { name: /Collapse deal/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "More" }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Collapse deal…" }));
    const dialog = screen.getByRole("dialog", { name: "Collapse this deal?" });
    await userEvent.type(within(dialog).getByLabelText("Reason (optional)"), "Failed the medical");
    await userEvent.click(within(dialog).getByRole("button", { name: "Confirm collapse" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/deals/d1/collapse", { reason: "Failed the medical" }));
  });

  it("without DEAL_WRITE there is nothing to do, and no collapse", async () => {
    canWrite.value = false;
    renderPage();
    expect(await screen.findByText("Your club's move")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Mark the agreement signed" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "More" }));
    expect(screen.queryByRole("menuitem", { name: "Collapse deal…" })).not.toBeInTheDocument();
  });

  it("never asks for fair value for a player identity", async () => {
    useAuthStore.setState({ user: { id: "u2", email: "bram@test", user_type: "PLAYER", is_superuser: false } as never });
    renderPage();
    await screen.findByRole("heading", { level: 1 });
    expect(api.get.mock.calls.some(([url]) => String(url).startsWith("/valuation/"))).toBe(false);
  });

  describe("against the fee model", () => {
    const loan = {
      deal_type: "LOAN", agreed_fee: 1_500_000, loan_fee: 1_500_000, option_to_buy: 9_000_000,
      obligation_to_buy: true, obligation_conditions: null, loan_start: "2026-10-05", loan_end: "2027-10-06",
    };
    /** The server's own sum, so the page is tested on what it asks for. */
    const withModel = () => api.get.mockImplementation(async (url: string, config?: { params?: { reference_price?: number } }) => {
      if (!url.startsWith("/valuation/")) return serve(url);
      const reference = config?.params?.reference_price;
      return { data: {
        fair_value: 20_500_000, fair_value_low: 15_000_000, fair_value_high: 26_100_000, confidence: "HIGH",
        as_of: new Date().toISOString(), breakdown: [],
        divergence: reference == null ? null
          : { reference_price: reference, pct: (reference / 20_500_000 - 1) * 100, band: "WELL_BELOW" },
      } as unknown as FairValueSignal };
    });

    it("counts the purchase price of a loan that must be bought", async () => {
      current = deal(loan);
      withModel();
      renderPage();
      expect(await screen.findByText("Total is 48.8% under")).toBeInTheDocument();
      const money = screen.getByRole("region", { name: "What you pay" });
      expect(money).toHaveTextContent("Loan fee£1.5MYou must then buy him for£9MTotal£10.5MModel valuerange £15M to £26.1M£20.5M");
    });

    it("shows the model alone for a loan with only an option", async () => {
      current = deal({ ...loan, obligation_to_buy: false });
      withModel();
      renderPage();
      expect(await screen.findByText("Model value")).toBeInTheDocument();
      expect(screen.getByText("You can then buy him for")).toBeInTheDocument();
      expect(screen.queryByText("Total")).not.toBeInTheDocument();
      expect(screen.queryByText(/% (under|over)/)).not.toBeInTheDocument();
    });

    it("says when a loan's start date has passed, until it completes", async () => {
      current = deal(loan);
      const { unmount } = renderPage();
      expect(await screen.findByText("This date has passed")).toBeInTheDocument();
      unmount();
      current = deal({ ...loan, status: "COMPLETED", stage: "COMPLETED" });
      renderPage();
      expect(await screen.findByRole("heading", { name: "Loan terms" })).toBeInTheDocument();
      expect(screen.queryByText("This date has passed")).not.toBeInTheDocument();
    });
  });

  it("keeps old ?tab= links working in the new tabs", async () => {
    const { unmount } = renderPage("/deals/d1?tab=overview");
    expect(await screen.findByRole("tab", { name: "Terms" })).toHaveAttribute("aria-selected", "true");
    unmount();
    renderPage("/deals/d1?tab=activity");
    expect(await screen.findByText("TIMELINE")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "More" })).toHaveAttribute("aria-selected", "true");
  });

  it("hides the fee from the More menu", async () => {
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "More" }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Mark fee undisclosed" }));
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/deals/d1/fee-visibility", { fee_undisclosed: true }));
  });

  it("puts the window and the collapse date in Key dates, and a loan elsewhere under the terms", async () => {
    current = deal({ expires_at: "2030-02-01T23:00:00Z" });
    api.get.mockImplementation(async (url: string) => url.endsWith("/real-world")
      ? { data: { hold: null, note: "In real life he is on loan at Aston Villa.", window: "Closed.", window_opens_at: "2030-01-01T00:00:00Z", window_country: "England" } }
      : serve(url));
    renderPage();
    const dates = await screen.findByRole("region", { name: "Key dates" });
    await waitFor(() => expect(dates).toHaveTextContent("England’s window opens. The deal can complete from here."));
    expect(screen.getByText("In real life he is on loan at Aston Villa.")).toBeInTheDocument();
    expect(screen.queryByText("Moved in real life")).not.toBeInTheDocument();
  });

  it("has one solid button, and an open form takes it over", async () => {
    current = deal({ stage: "PERSONAL_TERMS" });
    const solid = () => screen.getAllByRole("button").filter((b) => b.classList.contains("bg-accent")).map((b) => b.textContent);
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Propose terms" }));
    expect(solid()).toEqual(["Send to player"]);
  });

  it("lets a writing club party mark instalments paid and update add-on clauses on a completed deal", async () => {
    current = deal({
      stage: "COMPLETED",
      status: "COMPLETED",
      instalments: [
        { id: "i1", due_date: "2027-07-01", amount: 2_700_000, paid: false, paid_at: null },
        { id: "i2", due_date: "2028-07-01", amount: 2_700_000, paid: true, paid_at: "2027-01-01T00:00:00Z" },
      ],
      clauses: [
        { id: "c1", clause_type: "APPEARANCES", trigger_description: "25 games", amount: 500_000, cap: null, status: "PENDING" },
      ],
    });
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: /2 instalments/ }));
    await userEvent.click(screen.getByRole("button", { name: "Mark paid" }));
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/deals/d1/instalments/i1/paid"));

    await userEvent.click(screen.getByRole("button", { name: /1 add-on/ }));
    await userEvent.click(screen.getByRole("button", { name: "Mark triggered" }));
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/deals/d1/clauses/c1/status", { status: "TRIGGERED" }));
  });
});
