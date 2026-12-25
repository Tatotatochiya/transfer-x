import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import FormBadge from "./FormBadge";

describe("FormBadge", () => {
  it("is plain text, rounded, also when the API sends a Decimal as a string", () => {
    const { rerender } = render(<FormBadge score={37.61} />);
    expect(screen.getByText("Form 38").className).not.toMatch(/\b(bg|ring)-/);
    rerender(<FormBadge score={"82.6" as unknown as number} />);
    expect(screen.getByText("Form 83")).toHaveClass("text-success-text");
  });

  it("says when there's no score, or a 0 from no games", () => {
    const { rerender } = render(<FormBadge score={null} />);
    expect(screen.getByText("None yet")).toBeInTheDocument();
    rerender(<FormBadge score={0} games={0} />);
    expect(screen.getByText("None yet")).toBeInTheDocument();
    rerender(<FormBadge score={0} games={5} />);
    expect(screen.getByText("Form 0")).toBeInTheDocument();
  });
});
