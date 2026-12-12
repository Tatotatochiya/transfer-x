import { Link } from "react-router-dom";

import Container from "./Container";
import ContactForm from "./ContactForm";
import { CONTACT_EMAIL, DEMO } from "./content";
import { Icon } from "./icons";
import { SectionHeading } from "./Section";

/** Book a demo / get in touch (marketing-page §6.11): what a demo is, beside the form. */
export default function DemoSection() {
  return (
    <section id="demo" aria-labelledby="demo-title" className="border-y border-border bg-page py-16 sm:py-20 lg:py-24">
      <Container className="grid items-start gap-10 lg:grid-cols-2 lg:gap-16">
        <div>
          <SectionHeading id="demo-title" kicker={DEMO.kicker} title={DEMO.title} lead={DEMO.lead} />
          <ul className="mt-7 space-y-4 text-body text-text-secondary">
            <li className="flex items-start gap-3"><Icon name="calendar" size={20} className="mt-0.5 text-text" /><span><strong className="font-semibold text-text">30 minutes</strong>, online or at your training ground</span></li>
            <li className="flex items-start gap-3"><Icon name="approval" size={20} className="mt-0.5 text-text" /><span><strong className="font-semibold text-text">Your people</strong>: directors, finance, recruitment, agents</span></li>
            {CONTACT_EMAIL && (
              <li className="flex items-start gap-3"><Icon name="mail" size={20} className="mt-0.5 text-text" />
                <span><strong className="font-semibold text-text">Prefer to write?</strong>{" "}
                  <a href={`mailto:${CONTACT_EMAIL}`} className="font-semibold text-accent hover:text-accent-hover">{CONTACT_EMAIL}</a></span>
              </li>
            )}
          </ul>
          <p className="mt-7 text-body text-text-muted">
            Already a member?{" "}
            <Link to="/login" className="font-semibold text-accent hover:text-accent-hover">Log in to the portal →</Link>
          </p>
        </div>
        <div className="mx-auto w-full max-w-[640px] lg:max-w-none">
          <ContactForm />
        </div>
      </Container>
    </section>
  );
}
