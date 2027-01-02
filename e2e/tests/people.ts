import { expect, test as base, type Browser, type Page, type TestInfo } from "@playwright/test";

/** The people backend/scripts/seed_browser_test.py makes, one set per size. */
export const SETS = {
  desktop: { buyer: "Ashford Rovers", seller: "Bramley Town", agent: "Robin Desk", player: "Danny Marlow" },
  phone: { buyer: "Calder United", seller: "Dunmore Athletic", agent: "Sam Pocket", player: "Eddie Farrow" },
} as const;

const PASSWORD = "browser-test-1";

/**
 * Playwright's test, with a list of what broke behind the page. It's checked
 * after every run, failed ones included, so the crash that stopped a step is
 * in the log beside it.
 */
export const test = base.extend<{ problems: string[] }>({
  problems: async ({}, use) => {
    const problems: string[] = [];
    await use(problems);
    expect(problems, "nothing broke behind the page").toEqual([]);
  },
});

/** A signed-in person in their own browser session. */
export interface Person {
  page: Page;
  /** Load an address from scratch, as a link or a refresh would. */
  open: (path: string) => Promise<void>;
}

/**
 * Anything that breaks behind the page fails the test, even when the screen
 * still looks right: an error the page didn't catch, one the error screen
 * caught (React logs those), or a server error.
 */
export function watch(page: Page, who: string, problems: string[]) {
  const add = (what: string) => problems.push(`${who} at ${new URL(page.url()).pathname}: ${what}`);
  page.on("pageerror", (e) => add(`page error: ${e.message}`));
  page.on("console", (m) => {
    // The browser logs every 4xx this way. Some are answers the app expects.
    if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) add(`console error: ${m.text()}`);
  });
  page.on("response", (r) => {
    if (r.status() >= 500) add(`${r.status()} from ${r.request().method()} ${new URL(r.url()).pathname}`);
  });
}

/**
 * Sign in as a seeded person: `buyer`, `seller` or `agent` here, or a nightly
 * one by set and role, as in `crawl.owner` (backend/scripts/seed_nightly.py).
 */
export async function signIn(browser: Browser, info: TestInfo, who: string, problems: string[]): Promise<Person> {
  const context = await browser.newContext(info.project.use);
  const page = await context.newPage();
  watch(page, who, problems);
  await page.goto("/login");
  await page.getByLabel(/email/i).fill(`${who}.${info.project.name}@${who.includes(".") ? "nightly" : "browser"}.test`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
  return { page, open: async (path) => { await page.goto(path); } };
}
