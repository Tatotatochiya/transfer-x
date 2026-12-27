import { beforeEach, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";

import { renderWithProviders } from "../../test/utils";
import EnquiryDetailPage from "./EnquiryDetailPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../components/conversation/ConversationPanel", () => ({ default: () => <p>MESSAGES</p> }));
vi.mock("../../context/ConfirmContext", () => ({ useConfirm: () => vi.fn() }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ addToast: vi.fn() }) }));
vi.mock("../../hooks/useClubCapabilities", () => ({ useClubCapabilities: () => ({ can: () => true }) }));

const enquiry = {
  id: "e1", player_id: "p1", player_name: "J. Bogle", status: "CLOSED", is_anonymous: false, role: "asking", whose_move: "neither",
  asking_club: { id: "c1", name: "Us" }, owning_club: { id: "c2", name: "Leeds" }, created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z", last_message: null, messages: [],
};
const show = () => renderWithProviders(
  <Routes><Route path="/enquiries/:id" element={<EnquiryDetailPage />} /></Routes>, { initialPath: "/enquiries/e1" });

beforeEach(() => { api.get.mockReset(); });

it("points to the offer that followed it, rather than only saying it's closed", async () => {
  api.get.mockResolvedValue({ data: { ...enquiry, offer_id: "o1" } });
  show();
  expect(await screen.findByRole("link", { name: /Open the offer/ })).toHaveAttribute("href", "/offers/o1");
  expect(screen.queryByText("This enquiry is closed.")).not.toBeInTheDocument();
});

it("says it's closed when a club closed it", async () => {
  api.get.mockResolvedValue({ data: enquiry });
  show();
  expect(await screen.findByText("This enquiry is closed.")).toBeInTheDocument();
});
