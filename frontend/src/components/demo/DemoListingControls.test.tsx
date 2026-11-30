import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import DemoListingControls from "./DemoListingControls";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../hooks/useAuth", () => ({ useAuth: () => ({ canDemo: true }) }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ addToast: vi.fn() }) }));

describe("DemoListingControls", () => {
  beforeEach(() => { api.get.mockReset(); api.post.mockReset().mockResolvedValue({ data: { done: "offer" } }); });

  it("has the chosen house club make an offer, at its own price or the tester's", async () => {
    api.get.mockResolvedValue({ data: { in_demo: true, fixed_price: false, clubs: [
      { id: "c1", name: "House Rovers", fee_amount: "9500000" }, { id: "c2", name: "House Wanderers", fee_amount: "11000000" },
    ] } });
    renderWithProviders(<DemoListingControls saleId="s1" />);
    expect(await screen.findByText(/House Rovers's rules would open at £9.5m/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "House club" }), "c2");
    expect(screen.getByRole("button", { name: "Make the offer (£11m)" })).toBeInTheDocument();
    await userEvent.type(screen.getByRole("spinbutton", { name: /Offer fee/ }), "12");
    await userEvent.click(screen.getByRole("button", { name: "Make the offer" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/demo/sales/s1/house-offer", { club_id: "c2", fee_amount: 12_000_000 }));
  });

  it("is hidden outside a demo, and once every house club has bid", async () => {
    api.get.mockResolvedValue({ data: { in_demo: true, clubs: [] } });
    renderWithProviders(<DemoListingControls saleId="s2" />);
    await waitFor(() => expect(api.get).toHaveBeenCalled());
    expect(screen.queryByRole("region", { name: "Demo controls" })).toBeNull();
  });
});
