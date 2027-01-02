import type { Page, Request, TestInfo } from "@playwright/test";

import { watch } from "../tests/people";
import { PAGES, routeOf, type Who } from "./pages";

const APP = "http://localhost:5173";
/** The app's API: the built page calls port 8001 of its own host. */
const API = ":8001";
/** To look into one part: NIGHTLY_ONLY=/scouting scripts/nightly-qa.sh -g owner */
const ONLY = process.env.NIGHTLY_ONLY ?? "";

/** Refusals that are normal, and why. Any other answer of 400 or more is a problem. */
const EXPECTED: { answer: string; why: string }[] = [
  { answer: "404 from GET /clubs/me", why: "the app asks which club is yours, and agents, players and staff have none" },
  { answer: "404 from GET /deals/:id/agent-negotiation", why: "nobody has proposed a commission on this deal" },
  { answer: "404 from GET /clubs/me/players/:id/account", why: "a player on loan with us: his own club invites him" },
  { answer: "503 from GET /ai/player-fit/:id", why: "this run has no AI key" },
  { answer: "503 from GET /ai/shortlist-review/:id", why: "this run has no AI key" },
];

/** Writes that are really reads or housekeeping. Every other one is stopped in the browser. */
const LET_THROUGH = [/^\/auth\/(login|refresh)$/, /^\/analytics\/events$/, /^\/monitoring\/client-errors$/, /^\/players\/feasibility\/batch$/];
/** Housekeeping the app does by itself on opening a page. Answered as done, without doing it. */
const PRETEND = [/^\/conversation\/read$/, /^\/lite\/resume$/, /^\/notifications\/[^/]+\/(read|opened)$/, /^\/ai\/suggestions\/used$/];

/** Never pressed: they'd end the visit, not test the page. */
const NEVER = /^(log|sign) out$|^reload page$/i;

const withoutIds = (path: string) => path.replace(/[0-9a-f]{8}-[0-9a-f-]{27}/g, ":id").replace(/\/\d+(?=\/|$)/g, "/:id");
/** The same button on twenty rows is one button: names and figures come out. */
const withoutNames = (text: string) =>
  text.replace(/\b[0-9a-f]{6,}…/g, "#").replace(/\b(Adam|Billy) \w+/g, "{player}").replace(/\b[A-Z]\w+( [A-Z]\w+)? (Rovers|Athletic)\b/g, "{club}").replace(/[\d,.]+/g, "#");

interface Control {
  id: string;
  /** What it is and says, the same on every row and page it appears on. */
  key: string;
  label: string;
  href: string | null;
}

interface Look {
  url: string;
  layers: number;
  focus: string;
  text: string;
  control: string | null;
  scroll: number;
}

/** Runs in the page: everything a press can visibly change. */
function look(id: string | null): Look {
  const shown = (e: Element) => e.checkVisibility({ checkVisibilityCSS: true, checkOpacity: true });
  const el = id ? document.querySelector(`[data-nightly="${id}"]`) : null;
  const active = document.activeElement;
  // Pressing a button focuses it, which proves nothing: only a move to a field counts.
  const field = active && active !== el && active.matches("input, textarea, select, [contenteditable=true]");
  const fields = Array.from(document.querySelectorAll<HTMLInputElement>("input, textarea, select"));
  return {
    url: location.href,
    layers: Array.from(document.querySelectorAll('[role=dialog], [role=menu], [role=listbox], details[open]')).filter(shown).length,
    focus: field ? `${active.tagName}#${active.id}.${active.getAttribute("name")}.${fields.indexOf(active as HTMLInputElement)}` : "",
    text: document.body.innerText + fields.map((f) => f.value).join("|"),
    control: el && Array.from(el.attributes).filter((a) => /^aria-|^data-state|^open$|^class$/.test(a.name)).map((a) => `${a.name}=${a.value}`).join(";") + el.textContent,
    scroll: Math.round(window.scrollY + Array.from(document.querySelectorAll("main, [class*=overflow]")).reduce((n, e) => n + e.scrollTop + e.scrollLeft, 0)),
  };
}

/** Runs in the page: mark and list what can be pressed. */
function findControls() {
  const out: { id: string; tag: string; label: string; href: string | null; where: string }[] = [];
  const layers = document.querySelectorAll("[role=dialog], [role=menu]");
  if (Array.from(layers).some((e) => e.checkVisibility())) return out;
  const known = "a[href], button, summary, [role=button], [role=tab], [role=link], [role=switch]";
  // A row or card that shows a hand is a control too, whatever it's made of.
  const hand = (e: Element) => e.matches("tr, li, div, article") && getComputedStyle(e).cursor === "pointer"
    && getComputedStyle(e.parentElement!).cursor !== "pointer" && !e.closest(known);
  const all = Array.from(document.querySelectorAll<HTMLElement>(`${known}, tr, li, div, article`)).filter((e) => e.matches(known) || hand(e));
  all.forEach((el, i) => {
    el.setAttribute("data-nightly", String(i));
    if (!el.checkVisibility({ checkVisibilityCSS: true, checkOpacity: true }) || el.closest("[aria-hidden=true], [inert]")) return;
    const box = el.getBoundingClientRect();
    if (box.width < 2 || box.height < 2 || box.right < 0) return; // a skip link, or off-screen
    if ((el as HTMLButtonElement).disabled || el.getAttribute("aria-disabled") === "true") return;
    // Pressing what's already chosen rightly does nothing.
    const chosen = ["aria-selected", "aria-pressed", "aria-checked"].some((a) => el.getAttribute(a) === "true") && !el.matches("[role=switch]");
    const current = el.getAttribute("aria-current");
    if (chosen || (current && current !== "false")) return;
    const label = (el.getAttribute("aria-label") || el.innerText || el.getAttribute("title") || "").replace(/\s+/g, " ").trim();
    const where = el.closest("header") ? "header" : el.closest("nav, aside") ? "nav" : "page";
    out.push({ id: String(i), tag: el.getAttribute("role") ?? el.tagName.toLowerCase(), label: label.slice(0, 80), href: el.getAttribute("href"), where });
  });
  return out;
}

export class Crawler {
  readonly found = new Map<string, { at: string; times: number }>();
  readonly visited = new Set<string>();
  private readonly pressed = new Set<string>();
  private readonly inFlight = new Set<Request>();
  /** Requests since the last press, and every address the page asks for by itself. */
  private recent: string[] = [];
  private readonly own = new Set<string>();
  private happened: string[] = [];
  private behind: string[] = [];
  private shots = 0;
  presses = 0;

  constructor(readonly page: Page, readonly who: string, private readonly info: TestInfo) {}

  /** Before the first page: stop the socket, take over the clock, and keep every write away from the server. */
  async start(): Promise<void> {
    const { page } = this;
    await page.clock.install();
    await page.routeWebSocket(/.*/, () => {});
    await page.route((url) => url.host.endsWith(API), async (route) => {
      const r = route.request();
      const path = new URL(r.url()).pathname;
      if (["GET", "HEAD", "OPTIONS"].includes(r.method()) || LET_THROUGH.some((p) => p.test(path))) return route.fallback();
      const headers = { "access-control-allow-origin": APP, "access-control-allow-credentials": "true" };
      if (PRETEND.some((p) => p.test(path))) return route.fulfill({ status: 204, headers });
      // What the app shows when the server says no is part of the test.
      return route.fulfill({ status: 409, headers, json: { detail: "The nightly run changes nothing" } });
    });

    watch(page, this.who, this.behind);
    page.on("request", (r) => {
      this.inFlight.add(r);
      if (!r.url().includes("/analytics/")) this.recent.push(`${r.method()} ${r.url()}`);
    });
    const done = (r: Request) => this.inFlight.delete(r);
    page.on("requestfinished", done);
    page.on("requestfailed", done);
    page.on("response", (r) => {
      const status = r.status();
      if (status < 400 || status >= 500 || !new URL(r.url()).host.endsWith(API)) return;
      const method = r.request().method();
      if (method !== "GET" && status === 409) return; // our own answer, above
      const path = withoutIds(new URL(r.url()).pathname);
      this.behind.push(`${status} from ${method} ${path}`);
    });
    page.on("popup", (p) => { this.happened.push("popup"); void p.close(); });
    page.on("download", (d) => { this.happened.push("download"); void d.cancel(); });
    page.on("filechooser", () => { this.happened.push("file chooser"); });
    page.on("dialog", (d) => { this.happened.push("dialog"); void d.dismiss(); });
  }

  /** Note a problem once, however many pages or rows it's on, with where it was first seen. */
  async problem(what: string, at = "", shot = true): Promise<void> {
    const before = this.found.get(what);
    if (before) before.times++;
    else this.found.set(what, { at, times: 1 });
    if (before || !shot || this.shots >= 25) return;
    const name = `${++this.shots}-${what.replace(/[^a-z0-9]+/gi, "-").slice(0, 80)}.png`;
    await this.page.screenshot({ path: this.info.outputPath(name) }).catch(() => {});
  }

  problems(): string[] {
    return [...this.found].map(([what, { at, times }]) => what + (at && ` [${at}]`) + (times > 1 ? ` (${times} times)` : ""));
  }

  private get here(): string {
    const path = new URL(this.page.url()).pathname;
    return routeOf(path) ?? path;
  }

  /** Wait until nothing is loading. With the clock paused, time is moved on by hand. */
  private async settle(paused = false): Promise<void> {
    let quiet = 0;
    for (let i = 0; i < 200; i++) {
      const loading = this.inFlight.size > 0 || (await this.page.evaluate(() =>
        Array.from(document.querySelectorAll(".animate-spin, .animate-pulse")).some((e) => e.checkVisibility())));
      quiet = loading ? 0 : quiet + 1;
      if (quiet >= 4) return;
      if (paused) await this.page.clock.runFor(40);
      await this.page.waitForTimeout(50);
    }
    const waiting = [...this.inFlight].map((r) => withoutIds(new URL(r.url()).pathname)).join(", ");
    await this.problem(`${this.here}: still loading after 10 seconds${waiting && ` (${waiting})`}`);
  }

  /** The clock can only be stopped at a moment still to come. On a busy machine a near one may already be past. */
  private async stopClock(): Promise<void> {
    for (const ahead of [500, 2_000, 10_000]) {
      const at = (await this.page.evaluate(() => Date.now())) + ahead;
      try {
        return await this.page.clock.pauseAt(at);
      } catch (e) {
        if (ahead === 10_000 || !/to the past/.test(String(e))) throw e;
      }
    }
  }

  async open(address: string): Promise<void> {
    await this.page.clock.resume();
    this.recent = [];
    await this.page.goto(address, { waitUntil: "load" });
    await this.settle();
    this.recent.forEach((r) => this.own.add(r));
    await this.stopClock();
    await this.settle(true);
    this.recent.forEach((r) => this.own.add(r));
  }

  /** The facts that fail a page, whatever is open on it. */
  async check(after = ""): Promise<void> {
    const at = `${this.here}${after && ` after ${after}`}`;
    // Not window.innerWidth: a phone browser widens that to fit a page that's too wide, hiding the fault.
    const screen = this.page.viewportSize()!.width;
    const seen = await this.page.evaluate((width) => ({
      broken: Array.from(document.images).filter((i) => i.complete && !i.naturalWidth && i.currentSrc && i.checkVisibility()).map((i) => i.currentSrc),
      errorScreen: /Something went wrong/.test(document.body.innerText) && /Reload page/.test(document.body.innerText),
      missing: /^404\s+Page not found/m.test(document.body.innerText),
      blank: document.body.innerText.trim().length < 20,
      // The page itself, or the area it scrolls in. A table that scrolls in its own box is fine.
      over: Math.max(document.documentElement.scrollWidth - width,
        ...Array.from(document.querySelectorAll("main"), (m) => m.scrollWidth - m.clientWidth)),
    }), screen);
    if (seen.errorScreen) await this.problem(`${at}: the error screen`);
    if (seen.missing) await this.problem(`${at}: page not found`);
    if (seen.blank) await this.problem(`${at}: an empty page`);
    for (const src of seen.broken) await this.problem(`image didn't load: ${withoutIds(src)}`, at);
    if (this.info.project.name === "phone" && seen.over > 2) await this.problem(`${this.here}: ${seen.over}px wider than the phone`, after && `after ${after}`);
    for (const b of new Set(this.behind.splice(0).map((x) => withoutIds(x).replace(/^\w+ at \S+: (?=\d{3} from )/, "")))) {
      if (!EXPECTED.some((e) => e.answer === b)) await this.problem(b, at);
    }
  }

  async links(): Promise<string[]> {
    const all = await this.page.evaluate(() => Array.from(document.querySelectorAll("a[href]"), (a) => (a as HTMLAnchorElement).href));
    return [...new Set(all)].filter((h) => h.startsWith(APP)).map((h) => h.slice(APP.length) || "/");
  }

  private async controls(): Promise<Control[]> {
    const all = await this.page.evaluate(findControls);
    return all
      .filter((c) => !NEVER.test(c.label) && !(c.href && !c.href.startsWith("/") && !c.href.startsWith("#")))
      .map((c) => {
        const target = c.href?.startsWith("/") ? routeOf(c.href.split(/[?#]/)[0]) ?? c.href : c.href;
        const name = withoutNames(c.label);
        // A menu is the same on every page; a link to a page is the same link on every row.
        const key = `${c.where === "page" ? this.here : c.where}|${c.tag}|${target && c.where === "page" ? target : name}`;
        return { id: c.id, key, href: c.href, label: name || `(no name) ${c.tag}` };
      });
  }

  /** Press one control. Returns whether anything came of it. */
  async press(id: string): Promise<{ worked: boolean; covered?: string }> {
    const { page } = this;
    this.recent = [];
    this.happened = [];
    const before = await page.evaluate(look, id);
    try {
      const control = page.locator(`[data-nightly="${id}"]`);
      // A card or row with buttons of its own: press its corner, or a button in the middle answers for it.
      const holds = await control.locator("a, button").count();
      await control.click({ timeout: 2_500, noWaitAfter: true, ...(holds && { position: { x: 8, y: 8 } }) });
    } catch (e) {
      const by = String(e).match(/<[^\n]+ intercepts pointer events/)?.[0];
      return { worked: false, covered: by ?? "it couldn't be pressed" };
    }
    this.presses++;
    const changed = async (all: boolean) => {
      if (this.happened.length) return true;
      // Later on, an address the page asks for by itself may be its own timer.
      if (this.recent.some((r) => all || !this.own.has(r))) return true;
      const now = await page.evaluate(look, id).catch(() => null); // null: the page itself was replaced
      return !now || now.url !== before.url || now.layers !== before.layers || now.control !== before.control
        || (now.focus !== before.focus && now.focus !== "")
        || (all && (now.text !== before.text || now.scroll !== before.scroll));
    };
    // The clock is stopped, so whatever happens now was caused by the press.
    await page.waitForTimeout(40);
    if (await changed(true)) return { worked: true };
    await page.clock.runFor(20);
    await page.waitForTimeout(40);
    if (await changed(true)) return { worked: true };
    for (let t = 0; t < 1500; t += 250) {
      await page.clock.runFor(250);
      await page.waitForTimeout(20);
      if (await changed(false)) return { worked: true };
    }
    return { worked: false };
  }

  /** Press everything on this page not pressed before, checking the page after each. */
  async pressAll(address: string, note: (address: string) => void): Promise<void> {
    const { page } = this;
    for (let turn = 0; turn < 80; turn++) {
      const c = (await this.controls()).find((x) => !this.pressed.has(x.key));
      if (!c) return;
      this.pressed.add(c.key);
      const from = this.here;
      let result = await this.press(c.id);
      if (!result.worked) {
        // Once more on a fresh page, before calling it dead.
        await this.open(address);
        const again = (await this.controls()).find((x) => x.key === c.key);
        if (!again) continue; // only there after another press
        result = await this.press(again.id);
        if (!result.worked) {
          await this.problem(result.covered ? `${from}: "${c.label}" can't be pressed: ${result.covered}` : `${from}: "${c.label}" does nothing`);
          continue;
        }
      }
      await this.settle(true);
      await this.check(`"${c.label}"`);
      const now = page.url().slice(APP.length);
      if (now !== address) note(now);
      const elsewhere = new URL(page.url()).pathname !== new URL(address, APP).pathname;
      if (!elsewhere && (await page.evaluate(look, null)).layers) {
        await page.keyboard.press("Escape");
        await this.settle(true);
      }
      if (elsewhere || (await page.evaluate(look, null)).layers) await this.open(address);
    }
    await this.problem(`${this.here}: more than 80 different controls, so some weren't pressed`, "", false);
  }

  /** Choose another value in each filter, and check the page. */
  async chooseAll(): Promise<void> {
    const selects = this.page.locator("select:visible:enabled");
    for (let i = 0; i < Math.min(await selects.count(), 12); i++) {
      const options = await selects.nth(i).locator("option:not([disabled])").count();
      if (options < 2) continue;
      await selects.nth(i).selectOption({ index: 1 }, { timeout: 2_500 }).catch(() => {});
      await this.settle(true);
      await this.check(`choosing in filter ${i + 1}`);
    }
  }

  /**
   * Visit every page listed for this person: the plain addresses first, then
   * the ones with an id, through the links that lead to them.
   */
  async visitAll(who: Who, press: (route: string) => boolean): Promise<void> {
    const mine = Object.keys(PAGES).filter((r) => PAGES[r].includes(who) && r.startsWith(ONLY));
    const queue = mine.filter((r) => !/:\w+(?!\?)\b/.test(r.replace(/\/:\w+\?/g, ""))).map((r) => r.replace(/\/:\w+\?/g, ""));
    const queued = new Set(queue);
    const taken = new Map<string, number>();
    // How many of each to open: every deal and offer is at a different point.
    const most = (route: string) => (route === "/deals/:id" ? 9 : /offers|messages/.test(route) ? 4 : route.includes(":") ? 2 : 1);
    const note = (address: string) => {
      const [path, query] = address.split("#")[0].split("?");
      const route = routeOf(path);
      const key = query ? `${path}?${[...new URLSearchParams(query).keys()].sort()}` : path;
      if (!route || !mine.includes(route) || queued.has(key) || queued.has(address)) return;
      const n = taken.get(route) ?? 0;
      if (n >= most(route)) return;
      taken.set(route, n + 1);
      queued.add(key);
      queue.push(address);
    };

    for (let address = queue.shift(); address; address = queue.shift()) {
      await this.open(address);
      const route = routeOf(address.split("?")[0]);
      this.visited.add(route ?? address);
      await this.check();
      (await this.links()).forEach(note);
      if (route && press(route)) {
        await this.pressAll(address, note);
        await this.open(address);
        await this.chooseAll();
      }
    }
    for (const r of mine) if (!this.visited.has(r)) await this.problem(`${r}: nothing ${who} can see leads to it`, "", false);
  }
}
