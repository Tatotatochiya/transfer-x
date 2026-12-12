import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "../../test/utils";
import SetupLine, { remainingLine } from "./SetupLine";

const onboarding = vi.hoisted(() => ({ value: null as unknown }));
vi.mock("../OnboardingChecklist", () => ({
  useOnboardingSteps: () => onboarding.value,
  ClubChecklist: () => <p>The full checklist</p>,
}));

const step = (short: string, done = false) => ({ id: short, label: `${short} label`, short, done, to: "/" });

describe("SetupLine", () => {
  it("names up to three steps still to do", () => {
    expect(remainingLine([step("Crest and colours"), step("Your squad"), step("Budgets", true), step("Your team"), step("Your name")]))
      .toBe("Crest and colours, your squad, your team");
  });

  it("shows progress and opens the checklist in a sheet", async () => {
    onboarding.value = { userId: "u", title: "Get your club set up", done: 3, dismiss: vi.fn(),
      steps: [step("Crest and colours"), step("Your squad", true), step("Budgets", true), step("Your team", true), step("Verification"), step("Your name")] };
    renderWithProviders(<SetupLine />);
    expect(screen.getByText("3/6")).toBeInTheDocument();
    expect(screen.getByText("Crest and colours, verification, your name")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Finish setting up your club/ }));
    expect(screen.getByText("The full checklist")).toBeInTheDocument();
  });

  it("is gone when setup is done or dismissed", () => {
    onboarding.value = null;
    const { container } = renderWithProviders(<SetupLine />);
    expect(container).toBeEmptyDOMElement();
  });
});
