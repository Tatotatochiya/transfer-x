import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import FairValueBadge from "./FairValueBadge";
import type { FairValueSignal, ValuationDivergence } from "../../types/api";
import type { ValuationBand } from "../../types/enums";

function makeSignal(overrides: Partial<FairValueSignal> = {}): FairValueSignal {
  return {
    player_id: "p1",
    fair_value: 66_500_000,
    fair_value_low: 56_600_000,
    fair_value_high: 76_500_000,
    currency: "GBP",
    performance_score: 90.58,
    confidence: "HIGH",
    model_version: "boxscore-v1",
    league_tier: 1,
    age_factor: 1.0,
    age: 25,
    minutes: 2700,
    as_of: new Date().toISOString(),
    breakdown: [
      { label: "Goals per 90", value: "0.80", norm: 1.0, weight: 35, contribution: 35.0 },
      { label: "Average rating", value: "7.6", norm: 0.8, weight: 20, contribution: 16.0 },
    ],
    divergence: null,
    ...overrides,
  };
}

function divergence(band: ValuationBand, pct: number): ValuationDivergence {
  return { reference_price: 80_000_000, pct, band };
}

describe("FairValueBadge", () => {
  it("renders nothing when signal is null", () => {
    const { container } = render(<FairValueBadge signal={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing when signal is undefined", () => {
    const { container } = render(<FairValueBadge signal={undefined} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("full strip: the price, the model and the gap in words, the rest in the breakdown", async () => {
    render(<FairValueBadge signal={makeSignal({ divergence: divergence("ABOVE", 20.3) })} />);
    expect(screen.getByText("Asking £80M")).toBeInTheDocument();
    expect(screen.getByText("Model £66.5M")).toBeInTheDocument();
    expect(screen.getByText("20.3% over model")).toBeInTheDocument();
    expect(screen.queryByText(/confidence|range/i)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Valuation breakdown" }));
    expect(screen.getByText("Range £56.6M–£76.5M")).toBeInTheDocument();
    expect(screen.getByText(/HIGH confidence/)).toBeInTheDocument();
    expect(screen.getByText(/as of/)).toBeInTheDocument();
  });

  it("uses the referenceLabel when given", () => {
    render(<FairValueBadge signal={makeSignal({ divergence: divergence("IN_LINE", 1.5) })} referenceLabel="Agreed fee" />);
    expect(screen.getByText("Agreed fee £80M")).toBeInTheDocument();
  });

  it("shows the model alone when there's nothing to compare", () => {
    render(<FairValueBadge signal={makeSignal()} />);
    expect(screen.queryByText(/Asking|over|under/)).not.toBeInTheDocument();
    expect(screen.getByText("Model £66.5M")).toBeInTheDocument();
  });

  it("colours the gap from the viewer's side", () => {
    const signal = makeSignal({ divergence: divergence("WELL_ABOVE", 45) });
    const { unmount } = render(<FairValueBadge signal={signal} />);
    expect(screen.getByText("45% over model")).toHaveClass("text-warning-text");
    unmount();
    render(<FairValueBadge signal={signal} side="seller" />);
    expect(screen.getByText("45% over model")).toHaveClass("text-success-text");
  });

  it("LOW confidence stays muted and says so", () => {
    render(<FairValueBadge signal={makeSignal({ confidence: "LOW", divergence: divergence("WELL_ABOVE", 45) })} />);
    expect(screen.getByText("45% over model, low confidence")).toHaveClass("text-text-muted");
  });

  it("compact shows the model and the gap, with no breakdown", () => {
    const { container } = render(<FairValueBadge signal={makeSignal({ divergence: divergence("ABOVE", 20.3) })} compact />);
    expect(container.textContent).toBe("Model £66.5M · 20.3% over");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("compact without a price to compare shows just the model", () => {
    const { container } = render(<FairValueBadge signal={makeSignal()} compact />);
    expect(container.textContent).toBe("Model £66.5M");
  });

  it("flags stale valuations (as_of older than 60 days)", () => {
    const old = new Date(Date.now() - 90 * 86_400_000).toISOString();
    render(<FairValueBadge signal={makeSignal({ as_of: old })} />);
    expect(screen.getByText(/as of /)).toBeInTheDocument();
  });
});
