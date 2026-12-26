import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import AskAboutButton from "./AskAboutButton";

describe("AskAboutButton", () => {
  it("opens Ask TransferEx about the thing, as an outlined button", () => {
    renderWithProviders(<AskAboutButton about="offer" id="o1" name="M. Senesi" size="sm" />);
    const link = screen.getByRole("link", { name: /Ask about this/ });
    expect(link).toHaveAttribute("href", "/ask?about=offer&id=o1&name=M.+Senesi");
    expect(link).toHaveTextContent(/^Ask about this$/);
    expect(link.className).toContain("ring-input-border");
    expect(link).toHaveAttribute("title", "Ask TransferEx about M. Senesi");
  });
});
