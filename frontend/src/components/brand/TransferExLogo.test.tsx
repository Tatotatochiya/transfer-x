import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import TransferExLogo from "./TransferExLogo";

describe("TransferExLogo", () => {
  it("is one image named TransferEx, whatever is drawn inside", () => {
    render(<TransferExLogo football />);
    const logo = screen.getByRole("img", { name: "TransferEx" });
    expect(logo).toHaveTextContent("TransferExFOOTBALL");
    // Its insides are hidden, so a screen reader says the name once.
    expect(screen.queryByText("FOOTBALL")?.closest("[aria-hidden='true']")).not.toBeNull();
  });

  it("adds FOOTBALL only when asked, and can be the mark alone", () => {
    const { rerender } = render(<TransferExLogo />);
    expect(screen.queryByText("FOOTBALL")).toBeNull();
    rerender(<TransferExLogo markOnly size={24} />);
    expect(screen.getByRole("img", { name: "TransferEx" })).not.toHaveTextContent("Transfer");
    expect(screen.getByRole("img", { name: "TransferEx" }).querySelector("svg")).toHaveAttribute("height", "24");
  });
});
