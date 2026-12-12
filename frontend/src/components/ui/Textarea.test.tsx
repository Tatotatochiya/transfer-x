import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import Textarea from "./Textarea";

describe("Textarea", () => {
  it("is labelled, three rows by default, and says what's wrong", () => {
    const { rerender } = render(<Textarea label="How can we help?" />);
    const box = screen.getByRole("textbox", { name: "How can we help?" });
    expect(box).toHaveAttribute("rows", "3");
    expect(box).not.toHaveAttribute("aria-invalid");
    rerender(<Textarea label="How can we help?" error="Tell us how we can help" />);
    expect(box).toHaveAttribute("aria-invalid", "true");
    expect(box).toHaveAccessibleDescription("Tell us how we can help");
  });
});
