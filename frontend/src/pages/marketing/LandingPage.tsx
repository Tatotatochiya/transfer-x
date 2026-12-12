import { useEffect } from "react";

import MarketingHeader from "../../components/marketing/MarketingHeader";
import MarketingFooter from "../../components/marketing/MarketingFooter";
import Hero from "../../components/marketing/Hero";
import Container from "../../components/marketing/Container";
import Values from "../../components/marketing/Values";
import Exchange from "../../components/marketing/Exchange";
import Features from "../../components/marketing/Features";
import HowItWorks from "../../components/marketing/HowItWorks";
import Spotlights from "../../components/marketing/Spotlights";
import WhoItsFor from "../../components/marketing/WhoItsFor";
import Vision from "../../components/marketing/Vision";
import Faq from "../../components/marketing/Faq";
import DemoSection from "../../components/marketing/DemoSection";

const TITLE = "TransferEx · The digital transfer exchange for football";

/**
 * TransferEx's public page (feature_spec/marketing-page): what a signed-out
 * visitor sees at `/`, and anyone at `/welcome`. Static: no data fetching.
 * Sets the title, gives anchors room under the sticky header, and opens on
 * the form for `#demo`.
 */
export default function LandingPage() {
  useEffect(() => {
    const before = document.title;
    document.title = TITLE;
    const root = document.documentElement;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    root.style.scrollPaddingTop = "72px";
    if (!reduced) root.style.scrollBehavior = "smooth";
    // Opened at a section (/#demo, /welcome#platform): the page loads lazily,
    // so the browser's own jump came before the section existed. Go there now.
    const target = window.location.hash.slice(1);
    if (target) {
      requestAnimationFrame(() => document.getElementById(target)?.scrollIntoView({ behavior: "instant" as ScrollBehavior }));
    }
    return () => {
      document.title = before;
      root.style.scrollPaddingTop = "";
      root.style.scrollBehavior = "";
    };
  }, []);

  return (
    <div id="top" className="min-h-screen bg-surface text-text">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-4 focus:py-2 focus:ring-2 focus:ring-accent">
        Skip to content
      </a>
      <MarketingHeader />
      <main id="main">
        {/* In order (marketing-page §1): hero and values, exchange, platform,
            how it works, the two spotlights, who it's for, vision, FAQ, demo. */}
        <section aria-labelledby="hero-title" className="relative overflow-hidden bg-surface pb-16 sm:pb-20 lg:pb-24">
          <Hero />
          <Container><Values /></Container>
        </section>
        <Exchange />
        <Features />
        <HowItWorks />
        <Spotlights />
        <WhoItsFor />
        <Vision />
        <Faq />
        <DemoSection />
      </main>
      <MarketingFooter />
    </div>
  );
}
