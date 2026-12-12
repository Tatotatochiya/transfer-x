import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import AdminContactRequestsPage from "./AdminContactRequestsPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

const row = {
  id: "r1", kind: "DEMO", name: "Sam Example", email: "sam@club.example", organisation: "Meridian FC",
  role: "Sporting director", message: "x".repeat(120), created_at: "2026-12-10T10:00:00Z", handled_at: null,
};

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter><AdminContactRequestsPage /></MemoryRouter></QueryClientProvider>);
}

describe("AdminContactRequestsPage", () => {
  beforeEach(() => {
    api.get.mockReset().mockResolvedValue({ data: { items: [row], total: 1, page: 1, page_size: 50 } });
    api.post.mockReset().mockResolvedValue({ data: { ...row, handled_at: "2026-12-11T10:00:00Z" } });
  });

  it("lists requests to handle, with long messages folded", async () => {
    renderPage();
    expect(await screen.findByText("Meridian FC")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/admin/contact-requests", { params: { page: 1, handled: false } });
    expect(screen.getByText("Demo")).toBeInTheDocument();
    expect(screen.getByText(`${"x".repeat(80)}…`)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "All" }));
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith("/admin/contact-requests", { params: { page: 1 } }));
  });

  it("marks one handled", async () => {
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Mark handled: Meridian FC, Sam Example" }));
    expect(api.post).toHaveBeenCalledWith("/admin/contact-requests/r1/handled");
  });
});
