import { describe, expect, it } from "vitest";
import { modelGap } from "./modelGap";

describe("modelGap", () => {
  it("says how far over or under the model a price is", () => {
    expect(modelGap(5.68, "buyer").text).toBe("5.7% over model");
    expect(modelGap(-11.7, "buyer").text).toBe("11.7% under model");
    expect(modelGap(0.04, "buyer").text).toBe("Same as model");
    expect(modelGap(5.68, "buyer").short).toBe("5.7% over");
  });

  it("is green or amber from 2%, from the viewer's side, and never red", () => {
    expect([-2, -1.9, 1.9, 2, 90].map((p) => modelGap(p, "buyer").colour)).toEqual(
      ["text-success-text", "text-text", "text-text", "text-warning-text", "text-warning-text"]);
    expect([-90, -2, 1.9, 2].map((p) => modelGap(p, "seller").colour)).toEqual(
      ["text-warning-text", "text-warning-text", "text-text", "text-success-text"]);
  });

  it("stays muted with low confidence, and says so", () => {
    expect(modelGap(40, "buyer", "LOW")).toEqual(
      { text: "40% over model, low confidence", short: "40% over, low confidence", colour: "text-text-muted" });
  });
});
