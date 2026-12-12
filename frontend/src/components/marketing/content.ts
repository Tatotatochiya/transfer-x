/**
 * Every word on the marketing page (feature_spec/marketing-page D6), as typed
 * arrays the sections render. Wording changes happen here, not in layout.
 *
 * The page is for internal demos first. Lines that are ahead of the product
 * carry a "§16" comment: build the feature, or change the line, before a
 * public launch (marketing-page §16).
 */
import type { IconName } from "./icons";

export const BRAND = "TransferEx"; // §16 #1: the portal is still TransferX

export const HERO = {
  eyebrow: "For clubs, agents and intermediaries",
  headline: "Bringing financial-market trading technology into the professional football transfer market.",
  lead: "TransferEx is one exchange where clubs and agents list players, run offers and close deals, with live pricing, a full audit trail and every budget and deadline in view.",
};

export const NAV_LINKS = [
  { label: "Platform", href: "#platform" },
  { label: "How it works", href: "#how" },
  { label: "Clubs and agents", href: "#who" },
  { label: "Our values", href: "#values" },
  { label: "FAQ", href: "#faq" },
];

/** The banner's values, word for word (D3). Q2: remove Community for four. */
export const VALUES: { title: string; text: string; icon: IconName }[] = [
  { title: "Integrity", text: "Building trust, fairness and accountability across the global football transfer market.", icon: "shieldCheck" },
  { title: "Transparency", text: "Clear pricing, real-time market information and greater visibility of every transaction.", icon: "eye" },
  { title: "Efficiency", text: "Direct club-to-club negotiation that simplifies transactions and cuts unnecessary cost.", icon: "bolt" },
  { title: "Innovation", text: "Financial-market trading technology and data analytics applied to professional football transfers.", icon: "bulb" },
  { title: "Community", text: "Connecting clubs, agents, players and stakeholders in a trusted, fair and collaborative ecosystem.", icon: "people" },
];

export const EXCHANGE = {
  kicker: "Built like an exchange",
  title: "The discipline of a trading desk, for transfers",
  lead: "Trading floors solved price discovery, fair access and audit decades ago. TransferEx brings the same ideas to the transfer market, in a product made for sporting directors, finance and agents.",
  points: [
    { title: "Live order book", text: "Every bid on a player ranked best first, with the model value and asking price beside it.", icon: "chart" },
    { title: "Fair and private", text: "Offers are seen only by the two clubs and the people you choose. Buyers can bid anonymously until the deal is accepted.", icon: "lock" },
    { title: "A record you can trust", text: "Every offer, counter, approval and signature is timestamped and stays with the deal.", icon: "record" },
  ] as { title: string; text: string; icon: IconName }[],
};

export const PLATFORM = {
  kicker: "The platform",
  title: "Everything a transfer needs, in one place",
  lead: "From the first search to the registration form, every step happens in TransferEx, with the same numbers in front of everyone who signs off.",
};

export const FEATURES: { title: string; text: string; icon: IconName; ai?: boolean }[] = [
  { title: "Live player market", text: "Browse players with model values, form and contracts. List your own at a fixed price or open to offers, with a reserve.", icon: "search" },
  { title: "Order book", text: "Every bid on a player ranked best first. Buyers can stay anonymous until you accept.", icon: "ranked" },
  { title: "Offer room", text: "Offers, counters and messages in one thread, with deadlines and whose move it is always clear.", icon: "chat" },
  { title: "Deal room", text: "From fee agreed to agent commission, personal terms, medical and registration, step by step.", icon: "clipboard" },
  { title: "Transfers board", text: "Every transfer by stage, buying and selling, with what's waiting on you at the top.", icon: "board" },
  { title: "Budgets and wages", text: "Transfer budget and wage room update as you bid, so the board always sees what's left.", icon: "wallet" },
  // §16 #3: there's no Finance role yet
  { title: "Team roles and approvals", text: "Owners, directors, scouts and finance each see what they need. Big offers go through approval first.", icon: "approval" },
  { title: "Ask TransferEx", text: "AI scout reports, a daily briefing and search in plain words: \"left-back under £3M, contract ending 2027\".", icon: "sparkle", ai: true },
  { title: "TransferEx Lite", text: "A phone-first view for directors: approve, answer and sign off from anywhere.", icon: "phone" },
  // §16 #4: the digest lists what's waiting on you, not what changed overnight
  { title: "Alerts and digest", text: "Notifications when it's your move, and a daily email of what changed overnight.", icon: "bell" },
  { title: "Windows and deadline day", text: "Transfer windows by country, with countdowns that keep deadline day calm.", icon: "clock" },
  { title: "Full audit trail", text: "Every offer, counter, approval and signature timestamped and kept with the deal.", icon: "record" },
];

export const HOW = {
  kicker: "How it works",
  title: "From a squad gap to a registered player",
  // Each step shows the Transfers board's stage bars for its column.
  steps: [
    { column: "talking", title: "List or search", text: "Put a player on the market, or find the profile you're missing in the live market." },
    { column: "offers", title: "Offer and counter", text: "Bids and counters in one room. The order book shows where you stand." },
    { column: "fee_agreed", title: "Agree the fee", text: "Accept the best offer. The deal room opens with the agreed terms." },
    { column: "terms", title: "Agent and player terms", text: "Agree the agent's commission and the player's personal terms." },
    { column: "paperwork", title: "Paperwork and complete", text: "Sign the agreement, record the medical, submit the registration." },
  ],
};

export const DEAL_ROOM = {
  kicker: "Deal room",
  title: "Agreed is not done. TransferEx takes it to the finish.",
  lead: "Once the fee is agreed, the deal room walks both clubs, the agent and the player through commission, personal terms, the transfer agreement, the medical and registration, so nothing stalls on deadline day.",
  ticks: ["Each step shows whose move it is", "Agents and players take part in their own steps", "Deadlines and reminders keep the deal moving"],
};

export const ASK = {
  kicker: "Ask TransferEx",
  title: "An analyst that knows your squad and the market",
  lead: "Ask in plain words and get players you can bid on. Generate a scout report on your squad's gaps, or start the day with a briefing on what moved overnight.",
  ticks: ["Search in plain words, not filter menus", "Scout reports on gaps, risks and needs", "A daily briefing on your transfers"],
};

export const WHO = {
  kicker: "Who it's for",
  title: "Made for everyone at the table",
  cards: [
    {
      title: "Clubs", icon: "shieldCheck" as IconName,
      text: "Sporting directors, heads of recruitment, finance and owners.",
      ticks: [
        "List players and run every offer in one place",
        "Budgets, wages and approvals built in",
        "Sporting director, finance and scouts on the same numbers", // §16 #3
        "Lite on the phone for directors",
      ],
      button: { label: "Book a club demo", mode: "demo" as const, variant: "primary" as const },
    },
    {
      title: "Agents and intermediaries", icon: "people" as IconName,
      text: "Registered agents representing players across leagues.",
      ticks: [
        "Represent your players on the same market the clubs use",
        "Agree commission and personal terms in the deal room",
        "Follow every deal your players are in",
        "No chasing numbers by phone and email",
      ],
      button: { label: "Get in touch", mode: "contact" as const, variant: "secondary" as const },
    },
  ],
};

export const VISION = {
  title: "Our vision",
  text: "To establish TransferEx as the leading global digital sports transfer exchange, starting with professional football and expanding into other professional sports.",
};

export const FAQ = {
  kicker: "FAQ",
  title: "Questions clubs ask",
  items: [
    // §16 #2: today the market and listings are public
    { q: "Who can see our offers and listings?", a: "Listings are visible to verified clubs and registered agents. Offers, counters and messages are visible only to the two clubs involved and the people you give access to in your own club. A buyer can bid anonymously until the offer is accepted." },
    { q: "Can agents and intermediaries use TransferEx?", a: "Yes. Agents get their own account to represent players, take part in commission and personal-terms negotiations, and follow the deals their players are in." },
    // §16 #5: the admin panel isn't designed for phones
    { q: "Does it work on a phone?", a: "Every page works on phones and tablets, and TransferEx Lite gives directors a simpler phone view for approving and answering on the go." },
    // §16 #9: someone has to own demo requests
    { q: "How do we get started?", a: "Book a demo. We set up your club, budgets and team roles with you, and your staff can start working in the portal straight away." },
  ],
};

export const DEMO = {
  kicker: "Book a demo",
  title: "See TransferEx with your own squad and budget",
  lead: "A 30-minute session with your sporting director and finance lead. We set up your club and walk through a live window with you.",
};

/** The form's role options (marketing-page §6.11); the server accepts these six. */
export const ROLES = ["Sporting director", "Head of recruitment", "Finance", "Owner or board", "Agent or intermediary", "Other"];

/** Footer links. Only pages that exist (§6.12); Terms, Security and Cookies come later (§16 #6). */
export const FOOTER = {
  tagline: "The digital transfer exchange for professional football.",
  columns: [
    {
      title: "Platform",
      links: [
        { label: "Live market", href: "#platform" },
        { label: "Offer and deal rooms", href: "#exchange" },
        { label: "Transfers board", href: "#platform" },
        { label: "Ask TransferEx", href: "#platform" },
        { label: "TransferEx Lite", href: "#platform" },
      ],
    },
    { title: "Company", links: [{ label: "About", href: "#values" }, { label: "Our values", href: "#values" }, { label: "Contact", href: "#demo" }] },
    { title: "Legal", links: [{ label: "Privacy", href: "/privacy" }] },
  ],
  values: "Integrity. Transparency. Efficiency. Innovation. Community.",
};

/** The address under "Prefer to write?" (Q5): hidden when unset. */
export const CONTACT_EMAIL: string | undefined = import.meta.env.VITE_CONTACT_EMAIL || undefined;
