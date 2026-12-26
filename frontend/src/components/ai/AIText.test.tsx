import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import AIText, { AIPoints, KeyFigures } from "./AIText";

const bold = (text: string) => {
  const { container } = render(<p><AIText>{text}</AIText></p>);
  return { text: container.textContent, bold: Array.from(container.querySelectorAll("strong")).map((e) => e.textContent) };
};

describe("AIText", () => {
  it("sets amounts, percentages, dates and statistics in bold, written as the app writes them", () => {
    expect(bold("Tottenham's £10m is 22% below £12.9m; it ends on 1 January 2027. He has 19 goals in 1,576 minutes.")).toEqual({
      text: "Tottenham's £10M is 22% below £12.9M; it ends on 1 January 2027. He has 19 goals in 1,576 minutes.",
      bold: ["£10M", "22%", "£12.9M", "1 January 2027", "19 goals", "1,576 minutes"],
    });
  });

  it("keeps a wage's half, euros and plain numbers", () => {
    expect(bold("On £37.5k a week, bought for €51M with 3 rivals.")).toEqual({
      text: "On £37.5K a week, bought for €51M with 3 rivals.", bold: ["£37.5K a week", "€51M"],
    });
  });

  it("drops stray markdown and leaves ordinary words alone", () => {
    expect(bold("**Sign** him in May, or £5 more")).toEqual({ text: "Sign him in May, or £5 more", bold: ["£5"] });
  });

  it("shows nothing without text", () => {
    const { container } = render(<><AIText>{null}</AIText><AIPoints items={[]} /><KeyFigures figures={[]} /></>);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("KeyFigures", () => {
  it("writes each kind of figure in the app's format", () => {
    render(<KeyFigures figures={[
      { label: "Fair value", value: 12_900_000, kind: "money", note: "the fee is 22% below" },
      { label: "Model range", value: [9_400_000, 16_400_000], kind: "money" },
      { label: "Next deadline", value: "2027-01-01", kind: "date" },
      { label: "Players", value: 37, kind: "number" },
      { label: "Best fee", value: null, kind: "money" },
    ]} />);
    for (const t of ["£12.9M", "the fee is 22% below", "£9.4M–£16.4M", "1 Jan 2027", "37", "—"]) {
      expect(screen.getByText(t)).toBeInTheDocument();
    }
  });
});
