import { useState } from "react";
import { expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import WageBudgetField from "./WageBudgetField";

function Form({ held }: { held?: number }) {
  const [yearly, setYearly] = useState("");
  return <WageBudgetField id="w" yearly={yearly} onChange={setYearly} held={held} />;
}

it("takes a yearly figure and shows the weekly one (review R-17)", async () => {
  render(<Form held={3_000_000} />);
  await userEvent.type(screen.getByLabelText("Wage budget a year (£)"), "208000000");
  expect(screen.getByLabelText("Wage budget a year (£)")).toHaveValue("208,000,000");
  expect(screen.getByText(/£4,000,000 a week/)).toBeInTheDocument();
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
});

it("asks when the figure looks weekly, or far too big", async () => {
  render(<Form held={3_000_000} />);
  const field = screen.getByLabelText("Wage budget a year (£)");
  await userEvent.type(field, "4000000");
  expect(screen.getByRole("status")).toHaveTextContent("below the £3,000,000 a week already held");
  await userEvent.clear(field);
  await userEvent.type(field, "12000000000");
  expect(screen.getByRole("status")).toHaveTextContent("The biggest Premier League wage bills");
});
