import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import Direction, { directionText } from "./Direction";

describe("Direction", () => {
  it("says which way a player goes, in words", () => {
    expect(directionText({ side: "BUYING", club: "Tottenham" })).toBe("Buying from Tottenham");
    expect(directionText({ side: "SELLING", club: "Brentford" })).toBe("Selling to Brentford");
    expect(directionText({ side: "BUYING", club: "Chelsea", loan: true })).toBe("Loan from Chelsea");
    expect(directionText({ side: "SELLING", club: "Fulham", loan: true })).toBe("Loan to Fulham");
    expect(directionText({ side: "SELLING", detail: "listed" })).toBe("Selling · listed");
    expect(directionText({ side: "BUYING", club: "A Premier League club" })).toBe("Buying from A Premier League club");
  });

  it("points left coming in and right going out, silently, with no colour", () => {
    const { container, rerender } = render(<Direction side="BUYING" club="Tottenham" />);
    const arrow = () => container.querySelector("svg")!;
    expect(arrow()).toHaveAttribute("aria-hidden", "true");
    expect(arrow()).toHaveClass("rotate-180");
    rerender(<Direction side="SELLING" club="Tottenham" />);
    expect(arrow()).not.toHaveClass("rotate-180");
    expect(screen.getByText("Selling to Tottenham").parentElement!.className).not.toMatch(/bg-|ring-/);
  });
});
