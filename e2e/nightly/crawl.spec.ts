import { expect, test } from "@playwright/test";

import { signIn } from "../tests/people";
import { Crawler } from "./crawl";
import { PAGES, REDIRECTS, routeDifferences, routeOf, type Who } from "./pages";

/**
 * Everyone in the crawl set visits every page listed for them (pages.ts), and
 * some press everything on it. Nothing is changed: every write is stopped in
 * the browser. All of a person's problems are reported together at the end.
 */
const LITE = (r: string) => r.startsWith("/lite") || r === "/deadline" || r.startsWith("/messages");
const PRESSES: Partial<Record<Who, (route: string) => boolean>> = {
  visitor: () => true,
  owner: () => true,
  scout: (r) => r.startsWith("/scouting"),
  seller: (r) => /^\/(deals|offers|enquiries|sales)\/:id/.test(r),
  director: LITE,
  agent: (r) => r.startsWith("/agent") || r === "/deals/:id",
  player: (r) => r.startsWith("/player/") || r === "/deals/:id",
  admin: (r) => r.startsWith("/admin"),
};

// One screenshot per problem instead: a trace of a whole visit is hundreds of megabytes.
test.use({ trace: "off", screenshot: "off" });

test("every page in the app is on the list", () => {
  expect(routeDifferences()).toEqual([]);
});

for (const who of new Set(Object.values(PAGES).flat())) {
  test(`${who} visits every page`, async ({ browser }, info) => {
    const page = who === "visitor"
      ? await (await browser.newContext(info.project.use)).newPage()
      : (await signIn(browser, info, `crawl.${who}`, [])).page;
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    const crawler = new Crawler(page, who, info);
    await crawler.start();
    await crawler.visitAll(who, PRESSES[who] ?? (() => false));
    if (who === "owner" || who === "director") {
      for (const [old, whose] of Object.entries(REDIRECTS)) {
        if (whose !== who) continue;
        await crawler.open(old);
        await crawler.check();
        const at = new URL(page.url()).pathname;
        if (at === old || !routeOf(at)) await crawler.problem(`${old} leads to ${at}`);
      }
    }
    console.log(`${info.project.name} ${who}: ${crawler.visited.size} pages, ${crawler.presses} presses`);
    expect(crawler.problems(), `what ${who} found`).toEqual([]);
  });
}
