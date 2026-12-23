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

  // Review R-03: the free figure already has this offer's hold taken off.
  const buyer = (over: object) => render(
    <BudgetImpactCard finance={{ transfer_remaining: "298000000.00", approval_threshold: 20_000_000 } as never} side="buyer"
      feeAmount={22_000_000} alreadyReserved={22_000_000} {...over} />,
  );

  it("doesn't take your own standing offer off your budget twice", () => {
    buyer({});
    expect(screen.getByText("£298M")).toBeInTheDocument();
    expect(screen.getByText("£22M already held for this offer")).toBeInTheDocument();
    expect(screen.queryByText("£276M")).not.toBeInTheDocument();
  });

  it("a counter costs only the difference, add-ons included", () => {
    buyer({ feeAmount: 28_000_000, addOns: 3_000_000, alreadyReserved: 25_000_000 });
    expect(screen.getByText("£292M")).toBeInTheDocument();
    expect(screen.getByText("−£6M more, with £25M already held")).toBeInTheDocument();
  });

  it("names an approver only for a manager at the threshold", () => {
    buyer({ role: "SPORTING_DIRECTOR" });
    expect(screen.getByText("No (within authority)")).toBeInTheDocument();
    buyer({ role: "MANAGER" });
    expect(screen.getByText("Yes (approval)")).toBeInTheDocument();
    buyer({ feeAmount: 500_000_000 });
    expect(screen.getByText("Over budget")).toBeInTheDocument();
  });
});
