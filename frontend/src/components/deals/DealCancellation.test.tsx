import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithProviders } from "../../test/utils";
import { ConfirmProvider } from "../../context/ConfirmContext";
import type { Deal } from "../../types/api";
import { CancellationRequestBanner, canAskToCancel } from "./DealCancellation";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), delete: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const deal = (over: Partial<Deal> = {}) => ({
  id: "d1", buyer_club_id: "b", seller_club_id: "s", status: "PENDING_COMPLETION", stage: "CONFIRMED",
  deal_type: "PERMANENT", is_release_clause: false,
  buyer_club: { id: "b", name: "Buyers FC" }, seller_club: { id: "s", name: "Sellers FC" },
  cancellation_requested_by_club_id: null, cancellation_reason: null, ...over,
} as unknown as Deal);

describe("Deal cancellation (TX-17)", () => {
  beforeEach(() => { api.post.mockReset().mockResolvedValue({ data: {} }); api.delete.mockReset().mockResolvedValue({ data: {} }); });

  it("is offered on a confirmed transfer between two clubs only", () => {
    expect(canAskToCancel(deal(), true, true)).toBe(true);
    expect(canAskToCancel(deal({ stage: "PAPERWORK", status: "IN_PROGRESS" }), true, true)).toBe(false);
    expect(canAskToCancel(deal({ deal_type: "PRE_CONTRACT" }), true, true)).toBe(false);
    expect(canAskToCancel(deal({ seller_club_id: null }), true, true)).toBe(false);
    expect(canAskToCancel(deal(), true, false)).toBe(false);
    expect(canAskToCancel(deal({ cancellation_requested_by_club_id: "b" }), true, true)).toBe(false);
  });

  it("lets the other club agree, after one more check", async () => {
    renderWithProviders(<ConfirmProvider>
      <CancellationRequestBanner deal={deal({ cancellation_requested_by_club_id: "b", cancellation_reason: "Work permit refused" })}
                                 myClubId="s" canDealWrite />
    </ConfirmProvider>);
    expect(screen.getByText("Buyers FC asks to cancel this transfer")).toBeInTheDocument();
    expect(screen.getByText("Reason: Work permit refused")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Agree to cancel" }));
    expect(api.post).not.toHaveBeenCalled();
    await userEvent.click(await screen.findByRole("button", { name: "Cancel the transfer" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/deals/d1/cancellation/answer", { agree: true }));
  });

  it("lets the asking club take it back", async () => {
    renderWithProviders(<ConfirmProvider>
      <CancellationRequestBanner deal={deal({ cancellation_requested_by_club_id: "b", cancellation_reason: "x y z" })}
                                 myClubId="b" canDealWrite />
    </ConfirmProvider>);
    expect(screen.getByText("You asked Sellers FC to cancel this transfer")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Agree to cancel" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Take back the request" }));
    await waitFor(() => expect(api.delete).toHaveBeenCalledWith("/deals/d1/cancellation"));
  });
});
