import { useEffect } from "react";

import MarketingHeader from "../../components/marketing/MarketingHeader";
import MarketingFooter from "../../components/marketing/MarketingFooter";
import Hero from "../../components/marketing/Hero";
import TrustStrip from "../../components/marketing/TrustStrip";
import PlatformOverview from "../../components/marketing/PlatformOverview";
import WhoItsFor from "../../components/marketing/WhoItsFor";
import VisionSection from "../../components/marketing/VisionSection";
import Faq from "../../components/marketing/Faq";
import DemoSection from "../../components/marketing/DemoSection";

const TITLE = "TransferEx · The digital transfer exchange for football";

/**
 * TransferEx's public page (6 high-level enterprise sections):
 * what a signed-out visitor sees at `/`, and anyone at `/welcome`.
 * Static: no data fetching.
 */
export default function LandingPage() {
  useEffect(() => {
    const before = document.title;
    document.title = TITLE;
    const root = document.documentElement;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    root.style.scrollPaddingTop = "72px";
    if (!reduced) root.style.scrollBehavior = "smooth";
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
        <Hero />
        <TrustStrip />
        <PlatformOverview />
        <WhoItsFor />
        <VisionSection />
        <Faq />
        <DemoSection />
      </main>
      <MarketingFooter />
    </div>
  );
}
