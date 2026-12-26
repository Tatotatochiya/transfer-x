import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import ApprovalsPage from "./ApprovalsPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: (c: string) => c === "APPROVE_ACTIONS", isLoading: false }) }));
vi.mock("../../hooks/useAuth", () => ({ useAuth: () => ({ user: { id: "u1" } }) }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ addToast: vi.fn() }) }));

const approval = (id: string) => ({
  id, club_id: "c", action_type: "PLACE_BID", amount: 6000000, requested_by_user_id: "u2", requested_by_email: "mia@club.test",
  requested_by_name: "Mia Lopez", status: "PENDING", decided_by_user_id: null, decided_at: null, failure_reason: null,
  created_at: "2026-10-04T08:00:00Z", expires_at: null, summary: `Bid ${id}`, player_id: null, player_name: null, budget_after: 12000000,
});

describe("ApprovalsPage", () => {
  beforeEach(() => { api.get.mockReset().mockResolvedValue({ data: [approval("a1"), approval("a2")] }); });

  it("makes only the first Approve solid", async () => {
    renderWithProviders(<ApprovalsPage />);
    expect(await screen.findByText("Waiting on your decision (2)")).toBeInTheDocument();
    const [first, second] = screen.getAllByRole("button", { name: "Approve" });
    expect(first).toHaveClass("bg-accent");
    expect(second).not.toHaveClass("bg-accent");
  });
});
