import { beforeEach, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import { DealDocuments } from "./DealRoomPanel";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ addToast: vi.fn() }) }));

const file = new File(["x"], "scouting.pdf", { type: "application/pdf" });

beforeEach(() => {
  api.get.mockReset().mockResolvedValue({ data: [] });
  api.post.mockReset().mockResolvedValue({ data: {} });
});

it("a club chooses who can see a file before it can upload one", async () => {
  renderWithProviders(<DealDocuments dealId="d1" viewerSide="buyer" />);
  expect(await screen.findByLabelText("Choose who can see it to upload a file")).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "My club only" }));
  await userEvent.upload(screen.getByLabelText(/Upload for your club only/), file);
  await waitFor(() => expect(api.post).toHaveBeenCalledTimes(1));
  expect((api.post.mock.calls[0][1] as FormData).get("audience")).toBe("BUYER_ONLY");
});

it("someone with one possible audience isn't asked, and is told who will see it", async () => {
  renderWithProviders(<DealDocuments dealId="d1" viewerSide={null} />);
  await userEvent.upload(await screen.findByLabelText(/Upload for both clubs, the agent and the player/), file);
  await waitFor(() => expect((api.post.mock.calls[0][1] as FormData).get("audience")).toBe("SHARED"));
});
