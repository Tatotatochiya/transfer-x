import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import DemoOfferControls from "./DemoOfferControls";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../hooks/useAuth", () => ({ useAuth: () => ({ canDemo: true }) }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ addToast: vi.fn() }) }));

describe("DemoOfferControls", () => {
  beforeEach(() => { api.get.mockReset(); api.post.mockReset().mockResolvedValue({ data: { done: "counter" } }); });

  it("makes the house club counter at the fee given", async () => {
    api.get.mockResolvedValue({ data: { in_demo: true, house_club: "Man City", side: "seller", house_move: true, actions: ["accept", "counter", "reject"] } });
    renderWithProviders(<DemoOfferControls offerId="o1" />);
    expect(await screen.findByText("Demo: make Man City answer now")).toBeInTheDocument();
    await userEvent.type(screen.getByRole("spinbutton", { name: /Counter fee/ }), "55");
    await userEvent.click(screen.getByRole("button", { name: "Counter" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/demo/offers/o1/make", { action: "counter", fee_amount: 55_000_000 }));
  });

  it("is hidden when it isn't the house club's move, or not a demo offer", async () => {
    api.get.mockResolvedValue({ data: { in_demo: true, house_club: "Man City", side: "seller", house_move: false, actions: [] } });
    const { unmount } = renderWithProviders(<DemoOfferControls offerId="o1" />);
    await waitFor(() => expect(api.get).toHaveBeenCalled());
    expect(screen.queryByRole("region", { name: "Demo controls" })).not.toBeInTheDocument();
    unmount();
    api.get.mockResolvedValue({ data: { in_demo: false } });
    renderWithProviders(<DemoOfferControls offerId="o2" />);
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole("region", { name: "Demo controls" })).not.toBeInTheDocument();
  });

  it("shows what its rules say, and sells to a rival on the tester's word", async () => {
    api.get.mockResolvedValue({ data: {
      in_demo: true, house_club: "Man City", side: "seller", house_move: true,
      actions: ["accept", "counter", "reject", "sell_to_rival"], rules: "counter at £10m",
      rivals: [{ club: "House Wanderers", fee_amount: "11000000.00" }], rival_clubs: [],
    } });
    renderWithProviders(<DemoOfferControls offerId="o3" />);
    expect(await screen.findByText(/Its rules say: counter at £10m/)).toBeInTheDocument();
    expect(screen.getByText(/Also on the table: House Wanderers £11m/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Sell to the rival" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/demo/offers/o3/make", { action: "sell_to_rival" }));
  });

  it("adds a rival offer even when it's the tester's move", async () => {
    api.get.mockResolvedValue({ data: {
      in_demo: true, house_club: "Man City", side: "seller", house_move: false, actions: [],
      rival_clubs: [{ id: "c9", name: "House Wanderers" }],
    } });
    renderWithProviders(<DemoOfferControls offerId="o4" />);
    expect(await screen.findByText("Demo: another club bids for him")).toBeInTheDocument();
    expect(screen.queryByText(/make Man City answer now/)).toBeNull();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Rival club" }), "c9");
    await userEvent.type(screen.getByRole("spinbutton", { name: /Rival fee/ }), "11");
    await userEvent.click(screen.getByRole("button", { name: "Add a rival offer" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/demo/offers/o4/rival", { club_id: "c9", fee_amount: 11_000_000 }));
  });
});
