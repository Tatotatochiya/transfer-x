import { useEffect } from "react";
import { Link } from "react-router-dom";

import Container from "../../components/marketing/Container";
import MarketingFooter from "../../components/marketing/MarketingFooter";
import MarketingHeader from "../../components/marketing/MarketingHeader";
import { CONTACT_EMAIL } from "../../components/marketing/content";

/*
 * PLACEHOLDER WORDING (marketing-page D7, §16 #8): this notice is a draft for
 * the internal demo and must go through legal review before a public launch.
 */

const TITLE = "Privacy · TransferEx";

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-8">
      <h2 className="text-section font-bold text-text">{title}</h2>
      <div className="mt-2 space-y-3 text-body text-text-secondary">{children}</div>
    </section>
  );
}

/** The website's privacy notice (marketing-page D7): what the contact form collects, why, and for how long. */
export default function PrivacyPage() {
  useEffect(() => {
    const before = document.title;
    document.title = TITLE;
    window.scrollTo(0, 0);
    return () => { document.title = before; };
  }, []);

  const contact = CONTACT_EMAIL
    ? <>write to <a href={`mailto:${CONTACT_EMAIL}`} className="font-semibold text-accent hover:text-accent-hover">{CONTACT_EMAIL}</a></>
    : <>use <Link to="/welcome#demo" className="font-semibold text-accent hover:text-accent-hover">the contact form</Link></>;

  return (
    <div className="min-h-screen bg-surface text-text">
      <MarketingHeader home="/welcome" />
      <main id="main" className="py-12 sm:py-16">
        <Container>
          <article className="max-w-[720px]">
            <h1 className="text-title-sm font-bold text-text sm:text-title">Privacy</h1>
            <p className="mt-3 text-lead text-text-secondary">
              How TransferEx handles what you send us through this website.
            </p>

            <Block title="Who we are">
              <p>TransferEx runs a digital transfer exchange for professional football clubs, agents and intermediaries.</p>
            </Block>

            <Block title="What we collect">
              <p>When you book a demo or send us a message, we keep your name, work email, club or agency, your role if you give it, and your message.</p>
              <p>To stop abuse we also keep a one-way scrambled form of your internet address. We can't turn it back into the address.</p>
            </Block>

            <Block title="Why">
              <p>Only to reply to you and arrange the demo you asked for. We don't add you to a mailing list and we don't sell or share your details.</p>
            </Block>

            <Block title="How long we keep it">
              <p>Twelve months from when you sent it. After that it's deleted automatically.</p>
            </Block>

            <Block title="Your choices">
              <p>To see what we hold about you, correct it, or have it deleted sooner, {contact}.</p>
            </Block>

            <p className="mt-10 text-small text-text-muted">
              Using TransferEx itself as a club or agent? Your organisation's agreement with us covers the data in the platform.
            </p>
          </article>
        </Container>
      </main>
      <MarketingFooter home="/welcome" />
    </div>
  );
}
