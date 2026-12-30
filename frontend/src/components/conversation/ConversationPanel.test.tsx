import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useAuthStore } from "../../store/auth";
import ConversationPanel from "./ConversationPanel";
import { goToMessageBox } from "../../lib/messageBox";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
const caps = vi.hoisted(() => ({ allowed: true }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: () => caps.allowed }) }));

const conversation = {
  messages: [
    { id: "1", source: "enquiry", audience: "both_clubs", audience_label: "Both clubs", author: "A Premier League club",
      mine: false, body: "Would you sell?", created_at: "2026-10-01T10:00:00Z", context: "Enquiry" },
    { id: "2", source: "deal", audience: "our_club", audience_label: "Only your club", author: "You",
      mine: true, body: "Hold at 20", created_at: "2026-10-02T10:00:00Z", context: "Deal" },
  ],
  can_post_to: [
    { key: "deal_everyone", label: "Both clubs, the agent and the player" },
    { key: "our_club", label: "Only your club" },
  ],
};

function renderPanel(qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })) {
  return render(<QueryClientProvider client={qc}><ConversationPanel context={{ dealId: "d1" }} /></QueryClientProvider>);
}

describe("ConversationPanel", () => {
  afterEach(() => useAuthStore.setState({ user: null }));

  it("lets a player write without a club role, saying who reads it, with no draft button", async () => {
    caps.allowed = false;
    useAuthStore.setState({ user: { id: "u1", user_type: "PLAYER" } as never });
    api.get.mockResolvedValue({ data: { messages: [], live: { deal_id: "d1" }, can_post_to: [
      { key: "deal_everyone", label: "Both clubs, your agent and you" }, { key: "with_my_agent", label: "You and your agent" }] } });
    renderPanel();
    await userEvent.selectOptions(await screen.findByRole("combobox"), "You and your agent");
    await userEvent.type(screen.getByLabelText("Message"), "I want 120k");
    expect(screen.queryByRole("button", { name: /draft/i })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Send to your agent only" }));
    expect(api.post).toHaveBeenCalledWith("/conversation", expect.objectContaining({ deal_id: "d1", audience: "with_my_agent", body: "I want 120k" }));
  });

  beforeEach(() => {
    api.get.mockReset().mockResolvedValue({ data: conversation });
    api.post.mockReset().mockResolvedValue({ data: conversation });
    caps.allowed = true;
    sessionStorage.clear();
  });

  it("takes someone who pressed Message to the box they write in", async () => {
    renderPanel();
    await screen.findByText("Would you sell?");
    goToMessageBox();
    await waitFor(() => expect(screen.getByLabelText("Message")).toHaveFocus());
  });

  it("marks the conversation read when it shows unread messages, and not otherwise", async () => {
    api.get.mockResolvedValue({ data: { ...conversation, unread: 2 } });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const refreshed = vi.spyOn(qc, "invalidateQueries");
    renderPanel(qc);
    await screen.findByText("Would you sell?");
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/conversation/read", null, { params: { deal_id: "d1" } }));
    // The Messages page, the menu's count and the alerts follow.
    await waitFor(() => expect(refreshed.mock.calls.map(([f]) => f?.queryKey?.[0])).toEqual(["conversations", "notifications"]));

    api.post.mockClear();
    api.get.mockResolvedValue({ data: { ...conversation, unread: 0 } });
    renderPanel();
    await screen.findAllByText("Would you sell?");
    expect(api.post).not.toHaveBeenCalledWith("/conversation/read", expect.anything(), expect.anything());
  });

  it("keeps an unsent message when the panel remounts, and forgets it once sent", async () => {
    const first = renderPanel();
    await screen.findByText("Would you sell?");
    await userEvent.type(screen.getByLabelText("Message"), "Half a thought");
    first.unmount();

    renderPanel();
    expect(await screen.findByLabelText("Message")).toHaveValue("Half a thought");
    await userEvent.selectOptions(screen.getByRole("combobox"), "our_club");
    await userEvent.click(screen.getByRole("button", { name: "Send to your club only" }));
    await waitFor(() => expect(screen.getByLabelText("Message")).toHaveValue(""));
    expect(sessionStorage.getItem('conversation-draft:{"deal_id":"d1"}')).toBeNull();
  });

  it("names a colleague and puts them on your side, but not in a note within the club", async () => {
    const said = (id: string, audience: string, body: string) => ({ ...conversation.messages[1], id, audience, body, mine: false, ours: true, author: "Dana Director" });
    api.get.mockResolvedValue({ data: { ...conversation, messages: [said("3", "both_clubs", "Our reply"), said("4", "our_club", "Our note")] } });
    renderPanel();
    expect((await screen.findByText("Our reply")).parentElement).toHaveTextContent("Dana Director");
    expect(screen.getByText("Our reply").parentElement?.parentElement).toHaveClass("justify-end");
    expect(screen.getByText("Our note").parentElement?.parentElement).toHaveClass("justify-start");
  });

  it("shows the whole transfer in order, and says who can read private messages", async () => {
    renderPanel();
    expect(await screen.findByText("Would you sell?")).toBeInTheDocument();
    expect(screen.getByText(/A Premier League club/)).toBeInTheDocument();
    expect(screen.getByText("Hold at 20").parentElement).toHaveTextContent("Only your club");
    expect(api.get).toHaveBeenCalledWith("/conversation", { params: { deal_id: "d1" } });
  });

  it("sends to the chosen audience", async () => {
    renderPanel();
    await screen.findByText("Would you sell?");
    await userEvent.type(screen.getByLabelText("Message"), "Note to self");
    // Nobody is chosen for them (review R-08).
    expect(screen.getByRole("combobox")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    await userEvent.selectOptions(screen.getByRole("combobox"), "our_club");
    await userEvent.click(screen.getByRole("button", { name: "Send to your club only" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/conversation",
      { deal_id: "d1", audience: "our_club", body: "Note to self" }));
  });

  it("remembers who they write to on this transfer, unless that's no longer offered", async () => {
    const first = renderPanel();
    await screen.findByText("Would you sell?");
    await userEvent.selectOptions(screen.getByRole("combobox"), "our_club");
    first.unmount();
    const second = renderPanel();
    expect(await screen.findByRole("combobox")).toHaveValue("our_club");
    second.unmount();

    api.get.mockResolvedValue({ data: { ...conversation, can_post_to: [conversation.can_post_to[0], { key: "with_agent", label: "Your club and the agent" }] } });
    renderPanel();
    await waitFor(() => expect(screen.getByRole("combobox")).toHaveValue(""));
  });

  it("asks nothing when only one audience is possible", async () => {
    api.get.mockResolvedValue({ data: { ...conversation, can_post_to: [{ key: "both_clubs", label: "Both clubs" }] } });
    renderPanel();
    expect(await screen.findByRole("button", { name: "Send to both clubs" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("has no composer without permission to write", async () => {
    caps.allowed = false;
    renderPanel();
    await screen.findByText("Would you sell?");
    expect(screen.queryByLabelText("Message")).not.toBeInTheDocument();
  });
});

describe("ConversationPanel on a deal", () => {
  beforeEach(() => {
    caps.allowed = true;
    sessionStorage.clear();
    api.post.mockReset().mockResolvedValue({ data: { ...conversation, live: { offer_id: null, enquiry_id: null, deal_id: "d1" } } });
    api.get.mockReset().mockImplementation((url: string) => Promise.resolve({
      data: url === "/conversation" ? { ...conversation, live: { offer_id: null, enquiry_id: null, deal_id: "d1" } }
        : url === "/deals/d1/participants" ? [{ user_id: "u9", label: "Leeds (seller)" }]
        : { available: false },
    }));
  });

  it("mentions people only on messages everyone can read", async () => {
    renderPanel();
    await screen.findByText("Would you sell?");
    await userEvent.selectOptions(screen.getByRole("combobox"), "deal_everyone");
    await userEvent.click(await screen.findByRole("button", { name: "@Leeds (seller)" }));
    await userEvent.type(screen.getByLabelText("Message"), "Over to you");
    await userEvent.click(screen.getByRole("button", { name: "Send to both clubs, the agent and the player" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/conversation",
      { deal_id: "d1", audience: "deal_everyone", body: "Over to you", mentioned_user_ids: ["u9"] }));
    await userEvent.selectOptions(screen.getByRole("combobox"), "our_club");
    expect(screen.queryByRole("button", { name: "@Leeds (seller)" })).not.toBeInTheDocument();
  });

  it("shows timeline rows between the messages", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={qc}><ConversationPanel context={{ dealId: "d1" }}
      timeline={[{ id: "e1", created_at: "2026-10-01T12:00:00Z", text: "Counter offer submitted" }]} /></QueryClientProvider>);
    expect(await screen.findByText(/Counter offer submitted/)).toBeInTheDocument();
  });
});
