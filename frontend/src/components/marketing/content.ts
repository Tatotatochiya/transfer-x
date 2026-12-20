/**
 * Every word on the marketing page (feature_spec/brand-unification-and-marketing),
 * as typed structures the 6 sections render. Wording changes happen here, not in layout.
 */
import type { IconName } from "./icons";

export const BRAND = "TransferEx";

export const HERO = {
  eyebrow: "For professional football clubs, agents and intermediaries",
  headline: "Bringing financial-market trading technology into the professional football transfer market.",
  lead: "TransferEx is an invitation-only exchange where clubs and registered agents run direct negotiations, govern spend, and close transfers with a full audit trail.",
};

export const NAV_LINKS = [
  { label: "Platform", href: "#platform" },
  { label: "Clubs & agents", href: "#who" },
  { label: "FAQ", href: "#faq" },
];

export const TRUST_PILLARS: { title: string; text: string; icon: IconName }[] = [
  {
    title: "Invitation-only access",
    text: "Every club and intermediary is verified before joining the exchange.",
    icon: "shieldCheck",
  },
  {
    title: "Confidential by default",
    text: "Offers, counters and budgets stay private to the parties involved. Buyers can approach anonymously until agreement.",
    icon: "lock",
  },
  {
    title: "Governance & approvals",
    text: "Role-based access across sporting directors, finance and ownership, with threshold sign-off built in.",
    icon: "approval",
  },
  {
    title: "Full audit trail",
    text: "Every offer, counter, approval and signature is timestamped in one permanent record.",
    icon: "record",
  },
];

export const PLATFORM = {
  kicker: "The platform",
  title: "Built like an exchange, tailored for football transfers",
  lead: "Replace fragmented calls, spreadsheets and email chains with one structured environment — from initial approach to completed registration.",
  pillars: [
    {
      title: "Direct price discovery",
      icon: "chart" as IconName,
      text: "Run private, structured club-to-club negotiations with live market context beside every bid.",
      ticks: [
        "List players as open to offers with club and league exclusions",
        "Compare bids in a live order book, with optional anonymous bidding",
        "Keep every offer, counter and deadline in a single private room",
      ],
    },
    {
      title: "Structured deal execution",
      icon: "clipboard" as IconName,
      text: "Take agreed transfers from handshake to completion with clear accountability at every stage.",
      ticks: [
        "Coordinate clubs, registered agents and players in one deal room",
        "Track agreements, medicals, registration and transfer windows",
        "Maintain a complete timestamped record for legal and compliance",
      ],
    },
    {
      title: "Budget & market intelligence",
      icon: "wallet" as IconName,
      text: "Give sporting directors, recruitment and finance the same live picture before committing capital.",
      ticks: [
        "Monitor transfer budgets, wage room and commitments in real time",
        "Benchmark fees against independent model valuations and form",
        "Use AI-assisted analysis scoped strictly to your club's own data",
      ],
    },
  ],
};

export const WHO = {
  kicker: "Who it's for",
  title: "Made for everyone at the table",
  cards: [
    {
      title: "Clubs",
      icon: "shieldCheck" as IconName,
      text: "For ownership, sporting directors, recruitment and finance teams.",
      ticks: [
        "Manage incoming and outgoing negotiations from one controlled workspace",
        "Enforce internal spending thresholds and role-based permissions",
        "Align sporting decisions with live transfer budgets and wage room",
      ],
      button: { label: "Book a club demo", mode: "demo" as const, variant: "primary" as const },
    },
    {
      title: "Agents and intermediaries",
      icon: "people" as IconName,
      text: "For licensed agents representing players across professional leagues.",
      ticks: [
        "Operate on verified mandates with clear representation records",
        "Negotiate client terms and commissions directly inside the deal room",
        "Track every active mandate and deal without chasing email threads",
      ],
      button: { label: "Get in touch", mode: "contact" as const, variant: "secondary" as const },
    },
  ],
};

export const VISION = {
  kicker: "Our principles",
  title: "Built for how professional transfers should work",
  pillars: [
    {
      title: "Integrity",
      icon: "shieldCheck" as IconName,
      text: "Building trust, fairness and accountability across every verified club, agent and player.",
    },
    {
      title: "Transparency",
      icon: "eye" as IconName,
      text: "Clear pricing, live deal status and full visibility for the clubs and agents in the deal — never exposed externally.",
    },
    {
      title: "Efficiency",
      icon: "bolt" as IconName,
      text: "Streamlining direct club-to-club negotiations, simplifying execution and cutting unnecessary costs.",
    },
    {
      title: "Innovation",
      icon: "bulb" as IconName,
      text: "Applying financial-market trading technology and data analytics to modernise professional transfers.",
    },
    {
      title: "Community",
      icon: "people" as IconName,
      text: "Connecting clubs, licensed agents and players in a trusted, collaborative global ecosystem.",
    },
  ],
  visionLabel: "Our Vision",
  visionStatement:
    "To establish TransferEx as the leading global digital sports transfer exchange, starting with professional football and expanding into other professional sports.",
};

export const FAQ = {
  kicker: "FAQ",
  title: "Questions clubs ask",
  items: [
    {
      q: "Who can see our listings, offers and budgets?",
      a: "Access to the exchange is invitation-only for verified clubs and registered intermediaries. Offers, counters and messages are visible only to the parties involved, internal budgets never leave your club, and buyers can bid anonymously until an offer is accepted.",
    },
    {
      q: "How do clubs and agents join TransferEx?",
      a: "Every organisation is onboarded by invitation. Book a demo with our team and we will verify your club or agency, configure roles and permissions, and get your staff running cleanly.",
    },
    {
      q: "Can agents and players take part in negotiations?",
      a: "Yes. Registered agents operate through their own portal to manage client mandates and participate in commission and personal-terms steps, while players can review and consent to their own terms directly.",
    },
    {
      q: "How does TransferEx support governance and audit?",
      a: "Clubs assign distinct permissions across ownership, sporting directors, transfer managers, finance and scouts, with approval thresholds on high-value commitments and a timestamped audit trail on every action.",
    },
  ],
};

export const DEMO = {
  kicker: "Book a demo",
  title: "See TransferEx in a private walkthrough",
  lead: "A 30-minute session tailored for your sporting director, finance lead or agency partners. We walk through a live window and show how TransferEx fits your governance.",
};

/** The form's role options (marketing-page §6.11); the server accepts these six. */
export const ROLES = ["Sporting director", "Head of recruitment", "Finance", "Owner or board", "Agent or intermediary", "Other"];

/** Footer links. Only pages that exist; Terms, Security and Cookies come later. */
export const FOOTER = {
  tagline: "The digital transfer exchange for professional football.",
  columns: [
    {
      title: "Platform",
      links: [
        { label: "Platform", href: "#platform" },
        { label: "Clubs & agents", href: "#who" },
        { label: "FAQ", href: "#faq" },
      ],
    },
    {
      title: "Company",
      links: [
        { label: "Trust & governance", href: "#trust" },
        { label: "Vision & principles", href: "#vision" },
        { label: "Book a demo", href: "#demo" },
      ],
    },
    {
      title: "Legal",
      links: [{ label: "Privacy", href: "/privacy" }],
    },
  ],
  note: "Invitation-only digital transfer exchange for professional football.",
};

/** The address under "Prefer to write?": hidden when unset. */
export const CONTACT_EMAIL: string | undefined = import.meta.env.VITE_CONTACT_EMAIL || undefined;
