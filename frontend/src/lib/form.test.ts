import { describe, expect, it } from "vitest";
import { formFill, formText, formTrendText } from "./form";

describe("form bands", () => {
  it("are green from 65, plain from 40, amber under it, and never red", () => {
    expect([65, 64, 40, 39, 0].map(formText)).toEqual(
      ["text-success-text", "text-text", "text-text", "text-warning-text", "text-warning-text"]);
    expect([65, 64, 40, 39, 0].map(formFill)).toEqual(
      ["bg-success", "bg-text-secondary", "bg-text-secondary", "bg-warning-fill", "bg-warning-fill"]);
  });

  it("puts the trend in words", () => {
    expect(formTrendText(-4.2)).toBe("4 lower than before");
    expect(formTrendText(3)).toBe("3 higher than before");
    expect(formTrendText(0.3)).toBeNull();
    expect(formTrendText(null)).toBeNull();
  });
});
