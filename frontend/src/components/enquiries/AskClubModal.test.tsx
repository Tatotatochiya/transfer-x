import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { renderWithProviders } from "../../test/utils";
import AskClubModal from "./AskClubModal";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const show = (club?: { id: string; name: string }) => renderWithProviders(
  <Routes>
    <Route path="/" element={<AskClubModal player={{ id: "p1", name: "J. Bogle" }} club={club} ownClubId="me" onClose={() => {}} />} />
    <Route path="/enquiries/:id" element={<p>ENQUIRY PAGE</p>} />
    <Route path="/offers/:id" element={<p>OFFER PAGE</p>} />
  </Routes>, { initialPath: "/" });

describe("AskClubModal", () => {
  beforeEach(() => {
    api.get.mockReset().mockResolvedValue({ data: { items: [{ id: "me", name: "Leeds" }, { id: "c1", name: "Leicester", league_name: "Championship" }] } });
    api.post.mockReset().mockResolvedValue({ data: { id: "e1" } });
  });

  it("writes to a suggested club and opens the conversation", async () => {
    show({ id: "c1", name: "Leicester" });
    expect(screen.queryByLabelText("Club")).not.toBeInTheDocument();
    expect(screen.getByText(/Leicester will see that your club is asking/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Send message" }));
    expect(api.post).toHaveBeenCalledWith("/enquiries/approach", { player_id: "p1", club_id: "c1", body: "Would you be interested in J. Bogle?" });
    expect(await screen.findByText("ENQUIRY PAGE")).toBeInTheDocument();
  });

  it("finds any other club, never your own", async () => {
    show();
    expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Club"), "Le");
    await userEvent.click(await screen.findByRole("button", { name: /Leicester/ }));
    expect(screen.queryByRole("button", { name: "Leeds" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Send message" }));
    await waitFor(() => expect(api.post.mock.calls[0][1]).toMatchObject({ club_id: "c1" }));
  });

  it("goes to the open conversation there already is, and says why when it can't send", async () => {
    api.post.mockRejectedValueOnce({ response: { status: 409, data: { detail: { message: "Open", offer_id: "o1" } } } });
    const first = show({ id: "c1", name: "Leicester" });
    await userEvent.click(screen.getByRole("button", { name: "Send message" }));
    expect(await screen.findByText("OFFER PAGE")).toBeInTheDocument();
    first.unmount();

    api.post.mockRejectedValueOnce({ response: { status: 400, data: { detail: "He's already in a deal" } } });
    show({ id: "c1", name: "Leicester" });
    await userEvent.click(screen.getByRole("button", { name: "Send message" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("He's already in a deal");
  });
});
