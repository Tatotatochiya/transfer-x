import { expect, it } from "vitest";
import { contractSpan } from "./contractTerms";

it("says when the contract ends, or how long older terms run", () => {
  expect(contractSpan("2031-06-30", 4)).toBe("until 30 Jun 2031");
  expect(contractSpan(null, 4)).toBe("for 4 years");
  expect(contractSpan(null, 1)).toBe("for 1 year");
  expect(contractSpan(undefined, null)).toBeNull();
});
