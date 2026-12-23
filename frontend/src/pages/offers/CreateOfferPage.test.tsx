import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { render } from "@testing-library/react";
import { useAuthStore } from "../../store/auth";
import CreateOfferPage from "./CreateOfferPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), defaults: { baseURL: "" } }));
vi.mock("../../lib/api", () => ({ default: api }));
const confirm = vi.hoisted(() => vi.fn());
vi.mock("../../context/ConfirmContext", () => ({ useConfirm: () => confirm }));
vi.mock("../../hooks/useAssistant", () => ({ useOfferCheck: () => ({ data: null }) }));
vi.mock("../../components/transfers/TransferWindowBanner", () => ({ default: () => null }));

function Where() {
  const loc = useLocation();
  return <p data-testid="where">{loc.pathname}</p>;
}

function renderWithClient(initialEntry: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 30_000 } },
  });
  const utils = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/offers/new" element={<CreateOfferPage />} />
          <Route path="/offers/:id" element={<Where />} />
          <Route path="/club/approvals" element={<Where />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { ...utils, queryClient };
}

describe("CreateOfferPage cache sync", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    confirm.mockResolvedValue(true);
    useAuthStore.setState({ accessToken: "tok", user: null } as never);
    api.get.mockImplementation((url: string) => {
      if (url === "/players/market/p-mainoo") {
        return Promise.resolve({
          data: {
            id: "p-mainoo",
            name: "K. Mainoo",
            position: "MID",
            status: "CONTRACTED",
            current_club: { id: "man-utd", name: "Manchester United" },
          },
        });
      }
      if (url === "/offers/active-for-player/p-mainoo") {
        return Promise.resolve({ data: null });
      }
      return Promise.resolve({ data: null });
    });
  });

  it("populates active-for-player cache and invalidates stale keys when an offer is created", async () => {
    const createdOffer = { id: "offer-123", status: "SENT", player_id: "p-mainoo", fee_amount: "30000000.00" };
    let posted = false;
    api.post.mockImplementationOnce(() => {
      posted = true;
      return Promise.resolve({ data: createdOffer });
    });
    api.get.mockImplementation((url: string) => {
      if (url === "/players/market/p-mainoo") {
        return Promise.resolve({
          data: {
            id: "p-mainoo",
            name: "K. Mainoo",
            position: "MID",
            status: "CONTRACTED",
            current_club: { id: "man-utd", name: "Manchester United" },
          },
        });
      }
      if (url === "/offers/active-for-player/p-mainoo") {
        return Promise.resolve({ data: posted ? createdOffer : null });
      }
      return Promise.resolve({ data: null });
    });

    const { queryClient } = renderWithClient("/offers/new?player_id=p-mainoo");
    queryClient.setQueryData(["offers", "active-for-player", "p-mainoo"], null);
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const feeInput = await screen.findByPlaceholderText("e.g. 25,000,000");
    await userEvent.type(feeInput, "30000000");
    await userEvent.click(screen.getByRole("button", { name: "Submit offer" }));

    await waitFor(() => {
      expect(screen.getByTestId("where")).toHaveTextContent("/offers/offer-123");
    });

    expect(queryClient.getQueryData(["offers", "active-for-player", "p-mainoo"])).toEqual(createdOffer);
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["offers"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["offers", "competition", "p-mainoo"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["clubs", "me"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["board"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["dashboard"] });
  });

  it("asks first, naming the player, the club and the fee; cancelling sends nothing", async () => {
    confirm.mockResolvedValue(false);
    renderWithClient("/offers/new?player_id=p-mainoo");
    await userEvent.type(await screen.findByPlaceholderText("e.g. 25,000,000"), "22000000");
    await userEvent.click(screen.getByRole("button", { name: "Submit offer" }));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(1));
    expect(confirm).toHaveBeenCalledWith(expect.objectContaining({
      title: "Send this offer to Manchester United?", confirmLabel: "Send offer",
      details: expect.arrayContaining([{ label: "Player", value: "K. Mainoo" }, { label: "Fee", value: "£22,000,000" }]),
    }));
    expect(api.post).not.toHaveBeenCalled();
    expect(screen.getByPlaceholderText("e.g. 25,000,000")).toHaveValue("22,000,000");
  });

  it("invalidates approvals and dashboard on 202 approval response", async () => {
    api.post.mockResolvedValueOnce({ data: { approval_id: "app-1" } });

    const { queryClient } = renderWithClient("/offers/new?player_id=p-mainoo");
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const feeInput = await screen.findByPlaceholderText("e.g. 25,000,000");
    await userEvent.type(feeInput, "30000000");
    await userEvent.click(screen.getByRole("button", { name: "Submit offer" }));

    await waitFor(() => {
      expect(screen.getByTestId("where")).toHaveTextContent("/club/approvals");
    });

    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["clubs", "me", "approvals"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["dashboard"] });
  });
});
