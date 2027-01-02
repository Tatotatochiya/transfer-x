import { expect, test as base } from "@playwright/test";

import { signIn } from "../tests/people";
import { Crawler } from "./crawl";
import { appRoutes, routeDifferences } from "./pages";

/**
 * The watchers watched: each fault is put in on purpose, and must be found.
 * Without this, a crawler that stopped noticing would look like good news.
 */
const test = base.extend<{ crawler: Crawler }>({
  crawler: async ({ browser }, use, info) => {
    const { page } = await signIn(browser, info, "crawl.seller", []);
    const crawler = new Crawler(page, "seller", info);
    await crawler.start();
    await use(crawler);
  },
});
test.use({ trace: "off", screenshot: "off" });

// The pages that refresh themselves most: any of their own requests could make a dead button look alive.
for (const address of ["/messages", "/board", "/dashboard"]) {
  test(`a dead button on ${address} is caught, and a slow one isn't`, async ({ crawler }) => {
    const { page } = crawler;
    await crawler.open(address);
    await page.evaluate(() => {
      const add = (id: string, press: () => void) => {
        const b = Object.assign(document.createElement("button"), { textContent: id, onclick: press });
        b.setAttribute("data-nightly", id);
        b.style.cssText = `position:fixed; z-index:999; top:${id === "dead" ? 200 : 260}px; left:40px; width:90px; height:44px`;
        document.body.append(b);
        return b;
      };
      add("dead", () => {});
      const slow = add("slow", () => setTimeout(() => slow.setAttribute("aria-expanded", "true"), 900));
    });
    expect(await crawler.press("dead")).toEqual({ worked: false });
    expect(await crawler.press("slow")).toEqual({ worked: true });
  });
}

test("a button under something else is caught", async ({ crawler }) => {
  await crawler.open("/club");
  await crawler.page.evaluate(() => {
    document.body.insertAdjacentHTML("beforeend",
      `<button data-nightly="under" style="position:fixed;top:200px;left:40px;width:90px;height:44px;z-index:998">Under</button>
       <div id="cover" style="position:fixed;inset:0;z-index:999"></div>`);
  });
  const { worked, covered } = await crawler.press("under");
  expect(worked).toBe(false);
  expect(covered).toContain("cover");
});

test("a dead card is caught, though a button inside it works", async ({ crawler }) => {
  await crawler.open("/club");
  await crawler.page.evaluate(() => {
    document.body.insertAdjacentHTML("beforeend",
      `<div data-nightly="card" role="button" style="position:fixed;top:200px;left:40px;width:200px;height:100px;z-index:999;padding:20px">
         <button style="width:160px;height:60px" onclick="this.closest('div').setAttribute('aria-expanded', 'true')">More</button></div>`);
  });
  expect(await crawler.press("card")).toEqual({ worked: false });
});

test("a crash, a server error and a missing image are caught", async ({ crawler }) => {
  const { page } = crawler;
  await page.route(/:8001\/sales\b/, (r) => r.fulfill({ status: 500, headers: { "access-control-allow-origin": "http://localhost:5173" }, body: "" }));
  await crawler.open("/sales/new");
  await page.evaluate(async () => {
    void Promise.reject(new Error("broken on purpose"));
    const image = Object.assign(new Image(), { src: "/no-such-picture.png", style: "width:40px;height:40px" });
    document.body.prepend(image);
    await new Promise((done) => { image.onerror = image.onload = done; });
    void fetch("http://localhost:8001/sales").catch(() => {});
  });
  await page.waitForTimeout(500);
  await crawler.check();
  const found = crawler.problems().join("\n");
  expect(found).toContain("broken on purpose");
  expect(found).toContain("500 from GET /sales");
  expect(found).toContain("image didn't load");
});

test("a page too wide for the phone is caught", async ({ crawler }, info) => {
  test.skip(info.project.name !== "phone", "only the phone is checked for this");
  await crawler.open("/club");
  await crawler.page.evaluate(() => document.body.insertAdjacentHTML("beforeend", `<div style="width:600px;height:20px"></div>`));
  await crawler.check();
  expect(crawler.problems().join()).toContain("wider than the phone");
});

test("a write never reaches the server", async ({ crawler }) => {
  await crawler.open("/club");
  const answer = await crawler.page.evaluate(async () => {
    const r = await fetch("http://localhost:8001/offers", { method: "POST" });
    return [r.status, (await r.json()).detail];
  });
  expect(answer).toEqual([409, "The nightly run changes nothing"]);
});

test("a route missing from the list is caught", () => {
  expect(appRoutes().length).toBeGreaterThan(80);
  expect(routeDifferences([...appRoutes(), "/brand-new"])).toEqual(["/brand-new is in App.tsx but not in e2e/nightly/pages.ts"]);
  expect(routeDifferences(appRoutes().filter((r) => r !== "/club")).join()).toContain("/club is in e2e/nightly/pages.ts but not in App.tsx");
  expect(appRoutes(`<Route element={<Shell />} path="/hidden" />`).join()).toContain("unreadable");
});
