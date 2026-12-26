import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import LiteAskPage from "./LiteAskPage";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ addToast: vi.fn() }) }));

const solid = () => screen.getAllByRole("button").filter((b) => b.classList.contains("bg-accent")).map((b) => b.textContent);

describe("LiteAskPage", () => {
  beforeEach(() => {
    api.get.mockReset().mockImplementation((url: string) => Promise.resolve({ data:
      url === "/ai/status" ? { available: true } : url === "/lite/ask/suggestions" ? { suggestions: [] } : { name: "Sam", label: "Sam" } }));
    api.post.mockReset();
  });

  it("has one solid button: Ask, then the newest answer's next step", async () => {
    renderWithProviders(<LiteAskPage />);
    expect(solid()).toEqual(["Ask"]);
    const ask = async (q: string) => {
      await userEvent.type(screen.getByLabelText("Your question"), q);
      await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    };
    api.post.mockResolvedValueOnce({ data: { answer: "Three.", links: [{ label: "Answer offers", path: "/lite/offers" }], fallback: false } });
    await ask("How many offers?");
    expect(await screen.findByText("Three.")).toBeInTheDocument();
    expect(solid()).toEqual(["Answer offers →"]);

    api.post.mockResolvedValueOnce({ data: { answer: null, links: [{ label: "Buy a player", path: "/lite/buy" }], fallback: true } });
    await ask("And who else?");
    expect(await screen.findByRole("button", { name: "Buy a player →" })).toBeInTheDocument();
    expect(solid()).toEqual(["Buy a player →"]);
  });
});
