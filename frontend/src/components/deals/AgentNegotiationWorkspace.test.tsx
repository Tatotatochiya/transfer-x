import { expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "../../test/utils";
import type { AgentNegotiation } from "../../types/api";
import AgentNegotiationWorkspace from "./AgentNegotiationWorkspace";

vi.mock("./NegotiationMessageThread", () => ({ default: () => null }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ addToast: vi.fn() }) }));

const neg = (over: Partial<AgentNegotiation>) => ({
  id: "n", deal_id: "d", commission_pct: 0.05, commission_amount: null, commission_payer: "BUYER",
  additional_conditions: null, club_agreement: "PENDING", proposed_by: "AGENT", ...over,
}) as AgentNegotiation;

it.each([
  [null, "Your move: propose your commission"],
  [neg({ commission_pct: null }), "Your move: propose your commission"],
  [neg({}), "Waiting for the club's answer"],
  [neg({ proposed_by: "BUYER" }), "Your move: answer the club's counter"],
  [neg({ club_agreement: "AGREED" }), "✓ Club has agreed"],
])("says whose move the commission is (review R-16)", (negotiation, text) => {
  renderWithProviders(<AgentNegotiationWorkspace dealId="d" negotiation={negotiation} />);
  expect(screen.getByText(text)).toBeInTheDocument();
  expect(screen.queryByText("Awaiting club agreement")).not.toBeInTheDocument();
});
