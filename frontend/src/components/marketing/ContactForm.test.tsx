import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithProviders } from "../../test/utils";
import ContactForm from "./ContactForm";
import { openDemo } from "./Section";

const api = vi.hoisted(() => ({ post: vi.fn() }));
vi.mock("../../lib/api", () => ({ default: api }));

async function fill(overrides: Partial<Record<string, string>> = {}) {
  const v = { name: "Sam Example", email: "sam@club.example", org: "Meridian FC", ...overrides };
  if (v.name) await userEvent.type(screen.getByLabelText("Full name"), v.name);
  if (v.email) await userEvent.type(screen.getByLabelText("Work email"), v.email);
  if (v.org) await userEvent.type(screen.getByLabelText("Club or agency"), v.org);
}

describe("ContactForm", () => {
  beforeEach(() => { api.post.mockReset().mockResolvedValue({ status: 201, data: { ok: true } }); });

  it("switching mode changes the labels, the button and what's required", async () => {
    renderWithProviders(<ContactForm />);
    expect(screen.getByRole("button", { name: "Book my demo" })).toBeInTheDocument();
    expect(screen.getByLabelText("What would you like to see? (optional)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Get in touch" }));
    expect(screen.getByRole("button", { name: "Send message" })).toBeInTheDocument();
    expect(screen.getByLabelText("How can we help?")).toBeRequired();
    expect(screen.getByLabelText("Your role (optional)")).not.toBeRequired();
  });

  it("a demo needs a role, and a message needs a message, before anything is sent", async () => {
    renderWithProviders(<ContactForm />);
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Book my demo" }));
    expect(screen.getByText("Choose your role")).toBeInTheDocument();
    expect(screen.getByLabelText("Your role")).toHaveFocus();
    await userEvent.click(screen.getByRole("tab", { name: "Get in touch" }));
    await userEvent.click(screen.getByRole("button", { name: "Send message" }));
    expect(screen.getByText("Tell us how we can help")).toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
  });

  it("hides the honeypot from people and the tab order", () => {
    renderWithProviders(<ContactForm />);
    const trap = document.querySelector<HTMLInputElement>('input[name="website"]')!;
    expect(trap).toHaveAttribute("tabindex", "-1");
    expect(trap.closest("[aria-hidden='true']")).toHaveClass("sr-only");
  });

  it("posts the request and thanks them by first name, with focus on the thanks", async () => {
    renderWithProviders(<ContactForm />);
    await fill();
    await userEvent.selectOptions(screen.getByLabelText("Your role"), "Sporting director");
    await userEvent.click(screen.getByRole("button", { name: "Book my demo" }));
    expect(api.post).toHaveBeenCalledWith("/public/contact-requests", {
      kind: "DEMO", name: "Sam Example", email: "sam@club.example", organisation: "Meridian FC",
      role: "Sporting director", message: null, website: "",
    });
    const thanks = await screen.findByRole("status");
    expect(thanks).toHaveTextContent("Thanks, Sam.");
    expect(thanks).toHaveFocus();
    await userEvent.click(screen.getByRole("button", { name: "Send another" }));
    expect(screen.getByLabelText("Full name")).toHaveValue("");
  });

  it("puts the server's field errors under their fields", async () => {
    api.post.mockRejectedValue({ response: { status: 422, data: { detail: [{ loc: ["body", "email"], msg: "value is not a valid email address" }] } } });
    renderWithProviders(<ContactForm />);
    await fill();
    await userEvent.selectOptions(screen.getByLabelText("Your role"), "Other");
    await userEvent.click(screen.getByRole("button", { name: "Book my demo" }));
    expect(await screen.findByText("value is not a valid email address")).toBeInTheDocument();
    expect(screen.getByLabelText("Work email")).toHaveFocus();
  });

  it("says when they've sent too many, and keeps what was typed when it fails", async () => {
    api.post.mockRejectedValueOnce({ response: { status: 429 } }).mockRejectedValueOnce(new Error("offline"));
    renderWithProviders(<ContactForm />);
    await fill();
    await userEvent.selectOptions(screen.getByLabelText("Your role"), "Other");
    await userEvent.click(screen.getByRole("button", { name: "Book my demo" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You've sent a few already");
    await userEvent.click(screen.getByRole("button", { name: "Book my demo" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("That didn't send. Please try again."));
    expect(screen.getByLabelText("Full name")).toHaveValue("Sam Example");
  });

  it("a Get in touch link elsewhere on the page opens it in that mode", async () => {
    renderWithProviders(<ContactForm />);
    act(() => openDemo("contact"));
    expect(screen.getByRole("button", { name: "Send message" })).toBeInTheDocument();
  });
});
