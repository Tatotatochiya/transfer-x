import { readFileSync } from "node:fs";

/** Who visits. "visitor" is signed out; the rest are the seed's crawl set. */
export type Who =
  | "owner" | "director" | "manager" | "finance" | "scout" | "readonly" | "seller" | "agent" | "player" | "admin" | "visitor";

const CLUB: Who[] = ["owner", "director", "manager", "finance", "scout", "readonly", "seller"];
const EVERYONE: Who[] = [...CLUB, "agent", "player"];

/**
 * Every page, and who visits it. An address with an id is visited through the
 * links that lead to it: if nobody listed ever finds one, that's a problem too.
 */
export const PAGES: Record<string, Who[]> = {
  "/": ["visitor", ...EVERYONE, "admin"],
  "/login": ["visitor"],
  "/welcome": ["visitor"],
  "/privacy": ["visitor"],
  "/register": ["visitor"],
  "/forgot-password": ["visitor"],
  "/players/market": ["visitor", ...EVERYONE],
  "/players/market/:id": ["visitor", ...EVERYONE],
  "/clubs": ["visitor", "owner", "agent"],
  "/clubs/:id": ["visitor", "owner", "agent"],
  "/world/teams/:id": ["admin"],
  "/compare": ["visitor", "owner"],
  "/transfers": EVERYONE,
  "/sales": ["owner", "agent"],
  "/sales/new": ["owner"],
  "/sales/:id": ["owner"],
  "/offers/new": ["owner"],
  "/offers/:id": ["owner", "seller", "readonly"],
  "/enquiries/:id": ["owner", "seller"],
  "/deals/:id": ["owner", "seller", "finance", "readonly", "agent", "player"],
  "/dashboard": CLUB,
  "/deadline": CLUB,
  "/club": CLUB,
  "/club/finance": CLUB,
  "/club/team": ["owner", "director"],
  "/club/squad-check": ["owner"],
  "/club/approvals": ["owner", "director", "manager", "finance"],
  "/board": CLUB,
  "/board/history": ["owner", "seller"],
  "/messages/:kind?/:id?": EVERYONE,
  "/ask": ["owner", "scout"],
  "/scouting/shortlists": ["owner", "scout"],
  "/scouting/shortlists/:id": ["owner", "scout"],
  "/notifications": EVERYONE,
  "/account": EVERYONE,
  "/lite": ["director"],
  "/lite/offers": ["director"],
  "/lite/offers/:offerId": ["director"],
  "/lite/approvals/:id": ["director"],
  "/lite/bid": ["director"],
  "/lite/ask": ["director"],
  "/lite/buy": ["director"],
  "/agent/pipeline": ["agent"],
  "/agent/dashboard": ["agent"],
  "/agent/profile": ["agent"],
  "/agent/clients/:mandateId": ["agent"],
  "/agent/roster/import": ["agent"],
  "/player/profile": ["player"],
  "/admin": ["admin"],
  "/admin/users": ["admin"],
  "/admin/clubs": ["admin"],
  "/admin/clubs/:id": ["admin"],
  "/admin/players": ["admin"],
  "/admin/players/:id": ["admin"],
  "/admin/sales": ["admin"],
  "/admin/deals": ["admin"],
  "/admin/offers": ["admin"],
  "/admin/import": ["admin"],
  "/admin/vendor": ["admin"],
  "/admin/analytics": ["admin"],
  "/admin/windows": ["admin"],
  "/admin/verification": ["admin"],
  "/admin/health": ["admin"],
  "/admin/jobs": ["admin"],
  "/admin/real-world-moves": ["admin"],
  "/admin/bring-in": ["admin"],
  "/admin/demo": ["admin"],
  "/admin/contact-requests": ["admin"],
  "/admin/errors": ["admin"],
  "/admin/ai": ["admin"],
  "/admin/audit": ["admin"],
};

/** Old addresses that send you on. Each must land on a page above. */
export const REDIRECTS: Record<string, Who> = {
  "/view-as": "owner",
  "/sales/mine": "owner",
  "/offers/received": "owner",
  "/offers/sent": "owner",
  "/deals": "owner",
  "/enquiries": "owner",
  "/notifications/preferences": "owner",
  "/lite/buy/budget": "director",
  "/lite/buy/results": "director",
};

/** Not visited, and why. */
export const EXCLUDED: Record<string, string> = {
  "/accept-invite": "needs the token in an invitation email",
  "/join": "needs the token in an invitation email",
  "/join/player": "needs the token in an invitation email",
  "/reset-password": "needs the token in a password email",
  "/lite/confirm/:token": "needs the token in a decision email",
  "/lite/actions/:actionId": "exists only after a decision is sent in Lite; the pull request browser test goes through it",
  "*": "the page for an address that doesn't exist",
};

/** The routes App.tsx declares, admin's nested ones in full. */
export function appRoutes(source = readFileSync("App.tsx", "utf8")): string[] {
  let parent = "";
  const found: string[] = [];
  for (const line of source.split("\n")) {
    const path = line.match(/<Route\s+path="([^"]+)"/)?.[1];
    if (path) {
      found.push(path.startsWith("/") || path === "*" ? path : `${parent}/${path}`);
      if (!line.trimEnd().endsWith("/>")) parent = path;
    } else if (/<Route\s/.test(line) && !/<Route index/.test(line)) {
      found.push(`unreadable: ${line.trim()}`); // never skipped without a word
    }
  }
  return found;
}

/** Routes in the app but not above, and the other way round. */
export function routeDifferences(routes = appRoutes()): string[] {
  const listed = [...Object.keys(PAGES), ...Object.keys(REDIRECTS), ...Object.keys(EXCLUDED)];
  return [
    ...routes.filter((r) => !listed.includes(r)).map((r) => `${r} is in App.tsx but not in e2e/nightly/pages.ts`),
    ...listed.filter((r) => !routes.includes(r)).map((r) => `${r} is in e2e/nightly/pages.ts but not in App.tsx`),
  ];
}

const ROUTES = [...Object.keys(PAGES), ...Object.keys(REDIRECTS), ...Object.keys(EXCLUDED)]
  .filter((r) => r !== "*")
  .map((route) => ({
    route,
    ids: (route.match(/:/g) ?? []).length,
    test: new RegExp(`^${route.replace(/\/:\w+\?/g, "(/[^/]+)?").replace(/:\w+/g, "[^/]+")}/?$`),
  }))
  .sort((a, b) => a.ids - b.ids); // "/sales/new" before "/sales/:id"

/** The route an address belongs to, or null if the app has none for it. */
export const routeOf = (path: string): string | null => ROUTES.find((r) => r.test.test(path))?.route ?? null;
