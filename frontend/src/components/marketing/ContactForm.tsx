import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import Button from "../ui/Button";
import Input from "../ui/Input";
import Select from "../ui/Select";
import Textarea from "../ui/Textarea";
import SegmentedControl from "../ui/SegmentedControl";
import { submitContactRequest } from "../../lib/contactRequests";
import { ROLES } from "./content";
import { DEMO_EVENT, type DemoMode } from "./Section";

type Field = "name" | "email" | "organisation" | "role" | "message";
type Values = Record<Field, string> & { website: string };
const EMPTY: Values = { name: "", email: "", organisation: "", role: "", message: "", website: "" };
const ORDER: Field[] = ["name", "email", "organisation", "role", "message"];
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const MODE = {
  demo: { message: "What would you like to see?", placeholder: "Our summer window, budgets and approvals…", submit: "Book my demo" },
  contact: { message: "How can we help?", placeholder: "Tell us what you're looking for…", submit: "Send message" },
};

/** The checks the server makes too (marketing-page §6.11), so most mistakes show before sending. */
export function validate(v: Values, mode: DemoMode): Partial<Record<Field, string>> {
  const e: Partial<Record<Field, string>> = {};
  const name = v.name.trim(), org = v.organisation.trim(), message = v.message.trim();
  if (name.length < 2) e.name = "Enter your full name";
  else if (name.length > 120) e.name = "Keep it under 120 characters";
  if (!EMAIL.test(v.email.trim())) e.email = "Enter a work email, like alex@yourclub.com";
  else if (v.email.trim().length > 254) e.email = "That email is too long";
  if (org.length < 2) e.organisation = "Enter your club or agency";
  else if (org.length > 160) e.organisation = "Keep it under 160 characters";
  if (mode === "demo" && !v.role) e.role = "Choose your role";
  if (mode === "contact" && !message) e.message = "Tell us how we can help";
  else if (v.message.length > 2000) e.message = "Keep it under 2,000 characters";
  return e;
}

/** FastAPI's 422 detail, field by field. */
function serverErrors(detail: unknown): Partial<Record<Field, string>> {
  const out: Partial<Record<Field, string>> = {};
  if (!Array.isArray(detail)) return out;
  for (const d of detail as { loc?: unknown[]; msg?: string }[]) {
    const field = (d.loc ?? []).find((l): l is Field => ORDER.includes(l as Field));
    if (field && !out[field]) out[field] = d.msg?.replace(/^Value error, /, "") ?? "Check this field";
  }
  return out;
}

/**
 * Book a demo or get in touch (marketing-page §6.11): one form, two modes,
 * posting to POST /public/contact-requests. Field errors under each field;
 * on success a status panel takes focus; on failure what was typed stays.
 * "Book a demo" links elsewhere on the page set the mode (Section.openDemo).
 */
export default function ContactForm() {
  const [mode, setMode] = useState<DemoMode>("demo");
  const [values, setValues] = useState<Values>(EMPTY);
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");
  const [failure, setFailure] = useState<string | null>(null);
  const [sentName, setSentName] = useState("");
  const nameRef = useRef<HTMLInputElement>(null);
  const doneRef = useRef<HTMLDivElement>(null);
  const formRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    const onDemo = (e: Event) => {
      setMode((e as CustomEvent<DemoMode>).detail);
      // After the anchor jump, so the field isn't scrolled away again.
      window.setTimeout(() => nameRef.current?.focus({ preventScroll: true }), 50);
    };
    window.addEventListener(DEMO_EVENT, onDemo);
    return () => window.removeEventListener(DEMO_EVENT, onDemo);
  }, []);

  useEffect(() => { if (state === "sent") doneRef.current?.focus(); }, [state]);

  const set = (field: keyof Values) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
    setValues((v) => ({ ...v, [field]: e.target.value }));
    if (errors[field as Field]) setErrors((x) => ({ ...x, [field]: undefined }));
  };

  function focusFirst(found: Partial<Record<Field, string>>) {
    const first = ORDER.find((f) => found[f]);
    if (first) formRef.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setFailure(null);
    const found = validate(values, mode);
    setErrors(found);
    if (Object.keys(found).length) return focusFirst(found);
    setState("sending");
    try {
      await submitContactRequest({
        kind: mode === "demo" ? "DEMO" : "CONTACT",
        name: values.name.trim(), email: values.email.trim(), organisation: values.organisation.trim(),
        role: values.role || null, message: values.message.trim() || null, website: values.website,
      });
      setSentName(values.name.trim().split(/\s+/)[0]);
      setState("sent");
    } catch (err) {
      setState("idle");
      const res = (err as { response?: { status?: number; data?: { detail?: unknown } } }).response;
      if (res?.status === 422) {
        const fromServer = serverErrors(res.data?.detail);
        setErrors(fromServer);
        if (Object.keys(fromServer).length) focusFirst(fromServer);
        else setFailure("Some details didn't look right. Please check and try again.");
      } else if (res?.status === 429) {
        setFailure("You've sent a few already. Please try again in an hour, or email us.");
      } else {
        setFailure("That didn't send. Please try again.");
      }
    }
  }

  function another() {
    setValues(EMPTY);
    setErrors({});
    setState("idle");
    window.setTimeout(() => nameRef.current?.focus(), 0);
  }

  const card = "rounded-[20px] bg-surface p-5 ring-1 ring-border shadow-[0_18px_40px_-24px_rgba(16,24,40,0.25)] sm:p-7";

  if (state === "sent") {
    return (
      <div ref={doneRef} tabIndex={-1} role="status" className={`${card} focus:outline-none`}>
        <span aria-hidden="true" className="grid h-11 w-11 place-items-center rounded-full bg-success-bg text-success-text">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
        </span>
        <p className="mt-4 text-headline font-bold text-text">Thanks, {sentName}.</p>
        <p className="mt-1.5 text-body text-text-secondary">We'll reply within one working day.</p>
        <Button variant="secondary" className="mt-6" onClick={another}>Send another</Button>
      </div>
    );
  }

  const copy = MODE[mode];
  return (
    <form ref={formRef} onSubmit={submit} noValidate className={card} aria-label={mode === "demo" ? "Book a demo" : "Get in touch"}>
      <SegmentedControl
        items={[{ key: "demo", label: "Book a demo" }, { key: "contact", label: "Get in touch" }]}
        active={mode} onChange={(k) => { setMode(k as DemoMode); setErrors({}); }}
        ariaLabel="What would you like?" idPrefix="contact"
      />
      <div id={`contact-panel-${mode}`} role="tabpanel" aria-labelledby={`contact-tab-${mode}`} className="mt-5 space-y-3.5">
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Input ref={nameRef} name="name" label="Full name" autoComplete="name" placeholder="Alex Morgan"
            value={values.name} onChange={set("name")} error={errors.name} required />
          <Input name="email" type="email" label="Work email" autoComplete="email" placeholder="alex@yourclub.com"
            value={values.email} onChange={set("email")} error={errors.email} required />
          <Input name="organisation" label="Club or agency" autoComplete="organization" placeholder="Meridian FC"
            value={values.organisation} onChange={set("organisation")} error={errors.organisation} required />
          <Select name="role" label={mode === "demo" ? "Your role" : "Your role (optional)"}
            value={values.role} onChange={set("role")} error={errors.role} required={mode === "demo"}>
            <option value="">Choose…</option>
            {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
          </Select>
        </div>
        <Textarea name="message" label={mode === "contact" ? copy.message : `${copy.message} (optional)`} placeholder={copy.placeholder}
          value={values.message} onChange={set("message")} error={errors.message} maxLength={2000} required={mode === "contact"} />
        {/* The honeypot: hidden from people and out of the tab order; bots fill it in. */}
        <div className="sr-only" aria-hidden="true">
          <label htmlFor="contact-website">Website</label>
          <input id="contact-website" name="website" type="text" tabIndex={-1} autoComplete="off"
            value={values.website} onChange={set("website")} />
        </div>
        {failure && <p role="alert" className="rounded-lg bg-danger-bg px-3 py-2 text-small font-semibold text-danger-text">{failure}</p>}
        <Button type="submit" size="lg" className="w-full lg:min-h-12" loading={state === "sending"} disabled={state === "sending"}>
          {state === "sending" ? "Sending…" : copy.submit}
        </Button>
        <p className="text-center text-caption text-text-muted">
          We'll reply within one working day. We use your details only to arrange the demo.{" "}
          <Link to="/privacy" className="font-semibold text-accent hover:text-accent-hover">Privacy</Link>
        </p>
      </div>
    </form>
  );
}
