import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes, useLocation } from "react-router-dom";

import { renderWithProviders } from "../../test/utils";
import { useAuthStore } from "../../store/auth";
import SaleDetailPage from "./SaleDetailPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), defaults: { baseURL: "" } }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../context/ConfirmContext", () => ({ useConfirm: () => vi.fn() }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: () => true }) }));
vi.mock("../../components/sales/SellerOrderBook", () => ({ default: () => null }));
vi.mock("../../components/sales/BuyerOrderBook", () => ({ default: () => null }));
vi.mock("../../components/demo/DemoListingControls", () => ({ default: () => null }));

const SELLER = { id: "chelsea", name: "Chelsea" };
const BUYER = { id: "arsenal", name: "Arsenal" };
let me: typeof SELLER | null = SELLER;
let sale: Record<string, unknown>;

const fixedPrice = (over: Record<string, unknown> = {}) => ({
  id: "s1", player_id: "p1", player: { id: "p1", name: "E. Fernández", position: "MID", photo_url: null },
  seller_club_id: SELLER.id, seller_club: SELLER, sale_type: "FIXED_PRICE", status: "OPEN",
  availability: "TRANSFER", asking_price: 75_000_000, deadline: null, notes: null, fair_value_signal: null, ...over,
});

function Where() {
  const loc = useLocation();
  return <p data-testid="where">{loc.pathname}{loc.search}</p>;
}

function renderPage() {
  api.get.mockImplementation((url: string) => {
    if (url === "/sales/s1") return Promise.resolve({ data: sale });
    if (url === "/clubs/me") return me ? Promise.resolve({ data: me }) : Promise.reject(new Error("no club"));
    return Promise.reject(new Error(`not needed: ${url}`));
  });
  return renderWithProviders(
    <Routes>
      <Route path="/sales/:id" element={<SaleDetailPage />} />
      <Route path="*" element={<Where />} />
    </Routes>,
    { initialPath: "/sales/s1" },
  );
}

describe("SaleDetailPage, a fixed-price listing", () => {
  beforeEach(() => {
    sale = fixedPrice();
    me = SELLER;
    useAuthStore.setState({ accessToken: "t", user: { id: "u", email: "sd@club.test", user_type: "CLUB", is_superuser: false } as never });
    api.get.mockReset();
  });

  it("the selling club sees Withdraw, never Make Offer on its own player", async () => {
    renderPage();
    expect(await screen.findByRole("button", { name: "Withdraw listing" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Make Offer" })).toBeNull();
  });

  it("the selling club changes what bidders see; a buyer isn't shown the setting", async () => {
    sale = fixedPrice({ bidder_visibility: "NOTHING" });
    api.put.mockResolvedValue({ data: sale });
    const { unmount } = renderPage();
    await userEvent.selectOptions(await screen.findByLabelText("What bidders see about other offers"), "RANKING");
    expect(api.put).toHaveBeenCalledWith("/sales/s1/bidder-visibility", { bidder_visibility: "RANKING" });
    unmount();
    me = BUYER;
    sale = fixedPrice({ bidder_visibility: null });
    renderPage();
    await screen.findByRole("button", { name: "Make Offer" });
    expect(screen.queryByLabelText("What bidders see about other offers")).toBeNull();
  });

  it("a buying club makes an offer against the listing", async () => {
    me = BUYER;
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Make Offer" }));
    expect(screen.getByTestId("where")).toHaveTextContent("/offers/new?player_id=p1&sale_id=s1");
    expect(screen.queryByRole("button", { name: "Withdraw listing" })).toBeNull();
  });

  it("a closed listing offers nothing, including open-to-offers listings", async () => {
    me = BUYER;
    sale = fixedPrice({ status: "CLOSED" });
    const { unmount } = renderPage();
    await screen.findByText("E. Fernández");
    expect(screen.queryByRole("button", { name: "Make Offer" })).toBeNull();
    unmount();

    sale = fixedPrice({ sale_type: "OPEN_TO_OFFERS", status: "WITHDRAWN" });
    renderPage();
    await screen.findByText("E. Fernández");
    expect(screen.queryByRole("button", { name: "Make Offer" })).toBeNull();
  });

  it("shows asking price once on fixed-price listings", async () => {
    me = BUYER;
    renderPage();
    await screen.findByRole("button", { name: "Make Offer" });
    expect(screen.getAllByText(/£75,000,000|£75M/)).toHaveLength(1);
  });

  it("signed out: asked to sign in once", async () => {
    useAuthStore.setState({ accessToken: null, user: null } as never);
    me = null;
    renderPage();
    await screen.findByText("E. Fernández");
    expect(screen.queryByRole("button", { name: "Make Offer" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Sign in to make offer" })).toBeNull();
    expect(screen.getAllByRole("button", { name: "Sign in" })).toHaveLength(1);
  });
});
