import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import BudgetImpactCard from "./BudgetImpactCard";

const finance = {
  transfer_remaining: 171_000_000,
  approval_threshold: 50_000_000,
} as never;

describe("BudgetImpactCard", () => {
  it("switches between accept and counter scenarios and recalculates projected budget live", async () => {
    render(
      <BudgetImpactCard
        finance={finance}
        side="seller"
        feeAmount={35_000_000}
        counterFee={37_000_000}
        weeklyWage={180_000}
        clubName="Arsenal"
      />,
    );

    expect(screen.getByText("£206M")).toBeInTheDocument();
    expect(screen.getByText(/\+£35M on completion/)).toBeInTheDocument();
    expect(screen.getByText("+£180,000/wk")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "If counter lands" }));
    expect(screen.getByText("£208M")).toBeInTheDocument();
    expect(screen.getByText(/\+£37M on completion/)).toBeInTheDocument();
  });
});
