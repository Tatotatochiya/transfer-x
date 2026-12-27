import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";

import { renderWithProviders } from "../../test/utils";
import type { ConversationRow } from "../../hooks/useConversations";
import { useAuthStore } from "../../store/auth";
import MessagesPage from "./MessagesPage";

const api = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../components/conversation/ConversationPanel", () => ({
  default: ({ context }: { context: object }) => <p>PANEL {JSON.stringify(context)}</p>,
}));

const row = (over: Partial<ConversationRow>): ConversationRow => ({
  kind: "offer", entity_id: "o1", link: "/offers/o1", refs: ["enquiry/e1", "offer/o1"], side: "BUYING", is_loan: false,
  player_id: "p1", player_name: "M. Ødegaard", player_photo_url: null, club_id: "c1", club_name: "Leeds", club_crest_url: null,
  anonymous: false, status: "Offer open", unread: 2, last_author: "Leeds", last_mine: false, last_at: "2025-12-12T10:00:00Z",
  last_body: "Would you go to £12M?", last_audience_label: null, ...over,
});
const masked = row({
  kind: "enquiry", entity_id: "e2", link: "/enquiries/e2", refs: ["enquiry/e2"], side: "SELLING", player_id: "p2", player_name: "Á. Pécsi",
  club_id: null, club_name: "A Premier League club", anonymous: true, status: "Enquiry open", unread: 0, last_author: "You", last_mine: true, last_body: "Make us an offer",
});

const show = (path = "/messages") => renderWithProviders(
  <Routes><Route path="/messages/:kind?/:id?" element={<MessagesPage />} /></Routes>, { initialPath: path });
const players = () => within(screen.getByRole("list")).getAllByRole("link").map((l) => l.textContent);

const question = row({
  kind: "question", entity_id: "q1", link: null, refs: ["question/q1"], side: null, parties: "You and Sam", player_id: null,
  player_name: "Sam", club_id: null, club_name: null, status: "Your question", last_author: "Sam", last_body: "Go to £7m",
});
const asUser = (user_type: string) => useAuthStore.setState({ user: { id: "u1", user_type } as never });

describe("MessagesPage", () => {
  afterEach(() => useAuthStore.setState({ user: null }));

  it("shows a question to a colleague, which has no page of its own", async () => {
    asUser("CLUB");
    api.get.mockResolvedValue({ data: { total: 2, items: [row({}), question] } });
    show("/messages/question/q1");
    expect(await screen.findByText('PANEL {"questionId":"q1"}')).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Open the/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Team" }));
    expect(players()).toHaveLength(1);
    expect(players()[0]).toContain("You and Sam");
  });

  it("gives an agent both clubs on each deal, and no buying or selling", async () => {
    asUser("AGENT");
    api.get.mockResolvedValue({ data: { total: 1, items: [row({ kind: "deal", entity_id: "d1", link: "/deals/d1", refs: ["deal/d1"], side: null, club_id: null, club_name: null, parties: "Leeds to Liverpool" })] } });
    show();
    expect(await screen.findByRole("link", { name: /Leeds to Liverpool/ })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Buying" })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /^Unread/ })).toBeInTheDocument();
  });

  beforeEach(() => { api.get.mockReset().mockResolvedValue({ data: { total: 2, items: [row({}), masked] } }); });

  it("lists each conversation with the club, the last message and what's new, and opens none by itself", async () => {
    show();
    const first = await screen.findByRole("link", { name: /Ødegaard/ });
    for (const text of ["Buying from Leeds", "Would you go to £12M?", "2 new", "Offer open", "12 Dec 2025"]) expect(first).toHaveTextContent(text);
    expect(first).not.toHaveTextContent("Leeds:");
    const second = screen.getByRole("link", { name: /Pécsi/ });
    expect(second).toHaveTextContent("Selling to A Premier League club");
    expect(second).toHaveTextContent("You: Make us an offer");
    expect(second).not.toHaveTextContent("new");
    expect(screen.queryByText(/PANEL/)).not.toBeInTheDocument(); // opening one marks it read
  });

  it("opens one beside the list, with a way to its offer and back", async () => {
    show();
    await userEvent.click(await screen.findByRole("link", { name: /Ødegaard/ }));
    expect(screen.getByText('PANEL {"offerId":"o1"}')).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open the offer/ })).toHaveAttribute("href", "/offers/o1");
    expect(screen.getByRole("link", { name: /All messages/ })).toHaveAttribute("href", "/messages");
    expect(within(screen.getByRole("list")).getByRole("link", { current: true })).toHaveTextContent("Ødegaard");
  });

  it("finds the conversation from an older part of it, and never links a hidden club", async () => {
    show("/messages/enquiry/e1");
    expect(await screen.findByRole("region", { name: "Messages about M. Ødegaard" })).toHaveTextContent('PANEL {"enquiryId":"e1"}');
    await userEvent.click(screen.getByRole("link", { name: /Pécsi.*Make us an offer/ }));
    const open = screen.getByRole("region", { name: "Messages about Á. Pécsi" });
    expect(within(open).queryByRole("link", { name: /Premier League club/ })).not.toBeInTheDocument();
  });

  it("filters and searches, without accents, and keeps the open one under Unread", async () => {
    show();
    await screen.findByRole("link", { name: /Ødegaard/ });
    await userEvent.type(screen.getByLabelText("Search a player or club"), "pecsi");
    expect(players()).toHaveLength(1);
    await userEvent.clear(screen.getByLabelText("Search a player or club"));
    await userEvent.type(screen.getByLabelText("Search a player or club"), "odegaard");
    expect(players()).toHaveLength(1);
    await userEvent.clear(screen.getByLabelText("Search a player or club"));

    await userEvent.click(screen.getByRole("tab", { name: "Selling" }));
    expect(players()).toEqual([expect.stringContaining("Pécsi")]);
    await userEvent.click(screen.getByRole("link", { name: /Pécsi/ }));
    await userEvent.click(screen.getByRole("tab", { name: "Unread, 1 with new messages" }));
    expect(players()).toHaveLength(2);
    expect(screen.getByText(/PANEL/)).toBeInTheDocument();
  });

  it("says so when there are none, and when they can't be loaded", async () => {
    api.get.mockResolvedValue({ data: { total: 0, items: [] } });
    const empty = show();
    expect(await screen.findByText("No messages yet")).toBeInTheDocument();
    empty.unmount();
    api.get.mockRejectedValue(new Error("down"));
    show();
    await waitFor(() => expect(screen.getByText("Couldn't load your messages")).toBeInTheDocument());
  });
});
