// Plays the whole transfer on three devices at once and films it. Each shot in
// script.json lasts at least as long as its line of narration; what happens
// between shots (page loads, the undo wait) stays off camera.
import fs from "node:fs";
import { createRequire } from "node:module";
import { Device, sleep } from "./human.mjs";

const { chromium, expect } = createRequire("/e2e/")("@playwright/test");
const OUT = "out/take";
const script = JSON.parse(fs.readFileSync("script.json", "utf8"));
const voice = JSON.parse(fs.readFileSync("out/voice/durations.json", "utf8"));
const [P, B, S] = ["Marcus Elwood", "Meridian FC", "Castlebrook United"];
const LEAD = 350, TAIL = 650; // quiet before and after each line

fs.rmSync(OUT, { recursive: true, force: true });
const browser = await chromium.launch({ channel: "chromium", args: ["--force-device-scale-factor=2", "--hide-scrollbars", "--lang=en-GB"], env: { ...process.env, LANGUAGE: "en_GB", LANG: "en_GB.UTF-8" } });
const open = (name, viewport, touch) => Device.open(browser, name, { viewport, touch }, "http://localhost:5173", OUT);
const laptop = await open("laptop", { width: 1280, height: 800 }, false);
const phone = await open("phone", { width: 390, height: 844 }, true);
const tablet = await open("tablet", { width: 1024, height: 768 }, true);

const btn = (d, name) => d.page.getByRole("button", { name }).first();
const dialog = (d) => d.page.getByRole("dialog");
const headline = (d) => d.page.locator("#deal-status-headline");
const card = (d, title) => d.page.getByRole("heading", { name: title }).first();

const shots = [];
let zooms;
/** Magnify part of a device's screen from now, or go back to all of it. */
const zoom = async (d, target, scale = 1.3) => {
  const b = target ? await d.box(target) : null;
  zooms.push({ device: d.name, at: Date.now(), scale: b ? scale : 1, x: b ? (b.x + b.width / 2) / d.viewport.width : 0.5, y: b ? (b.y + b.height / 2) / d.viewport.height : 0.5 });
};
/** Close in on the page beside the laptop's menu, level with `target`, so no words are cut at the sides. */
const beside = async (target, scale = 1.26) => {
  const b = await laptop.box(target);
  zooms.push({ device: "laptop", at: Date.now(), scale, x: 0.196 + 0.5 / scale, y: (b.y + b.height / 2) / laptop.viewport.height });
};
/** Film `act` as this shot. `from` can be a moment already past: the cameras never stop. */
async function shot(id, act, { from } = {}) {
  zooms = [];
  const start = from ?? Date.now();
  await act();
  const need = LEAD + voice[id] * 1000 + TAIL, short = start + need - Date.now();
  if (short > 0) await sleep(short);
  const end = Date.now();
  shots.push({ id, start, end, zooms });
  console.log(`  ${id.padEnd(16)} ${((end - start) / 1000).toFixed(1)}s, narration ${voice[id]}s`);
}

async function signIn(d, who) {
  await d.page.goto("/login");
  await d.page.getByLabel(/email/i).fill(`${who}@demo.video`);
  await d.page.getByLabel("Password", { exact: true }).fill("demo-video-1");
  await btn(d, "Sign in").click();
  await expect(d.page).not.toHaveURL(/\/login/);
}
const openPlayer = async (d) => {
  await d.goto("/players/market");
  await d.page.getByRole("searchbox", { name: "Search players" }).fill(P);
  await d.page.getByRole("link", { name: P }).first().click();
  await expect(d.page.getByRole("heading", { name: P }).first()).toBeVisible();
  await d.page.waitForLoadState("networkidle").catch(() => {});
  await sleep(600);
};

try {
  await signIn(laptop, "buyer"); await signIn(phone, "seller"); await signIn(tablet, "agent");
  await openPlayer(phone);
  await tablet.goto("/agent/pipeline");
  for (const d of [laptop, phone, tablet]) await d.record();

  await shot("list", async () => {
    await sleep(1500);
    await phone.press(btn(phone, "List for sale"));
    const form = dialog(phone);
    await sleep(500);
    await phone.type(form.getByLabel(/^Guide price/), "24000000");
    await sleep(700);
    await phone.reveal(form.getByLabel(/^What bidders see/), 0.45);
    await sleep(1800);
    await phone.press(form.getByRole("button", { name: "List player" }));
    await expect(form).toHaveCount(0);
    await sleep(1400);
  });

  await openPlayer(laptop);
  await shot("value", async () => {
    await sleep(900);
    const value = laptop.page.getByText("Model value", { exact: true }).first();
    await beside(value);
    const b = await laptop.box(value);
    await laptop.glide(b.x + 130, b.y + 70);
    await sleep(2300);
    const form = await laptop.box(laptop.page.getByText(/^Form, last/).first());
    await laptop.glide(form.x + 40, form.y + 40);
    await sleep(1500);
    await zoom(laptop, null);
    await laptop.press(laptop.page.getByRole("link", { name: "Make an offer" }));
    await expect(laptop.page.getByLabel(/fee/i).first()).toBeVisible();
    await sleep(300);
  });

  await sleep(700);
  await shot("offer", async () => {
    await sleep(400);
    await laptop.type(laptop.page.getByLabel(/fee/i).first(), "20000000");
    await beside(laptop.page.getByText("Budget after").first());
    await sleep(2200);
    await zoom(laptop, null);
    await laptop.press(btn(laptop, "Submit offer"), { where: 0.7 });
    await sleep(500);
    const send = dialog(laptop).getByRole("button", { name: "Send offer" });
    await zoom(laptop, dialog(laptop), 1.3);
    await sleep(1500);
    await laptop.press(send);
    await zoom(laptop, null);
    await expect(laptop.page).toHaveURL(/\/offers\//);
    await sleep(1300);
  });

  await phone.goto("/lite", btn(phone, /Answer offers/));
  let undo = 0;
  await shot("counter", async () => {
    await sleep(900);
    await phone.press(btn(phone, /Answer offers/));
    const link = phone.page.getByRole("link", { name: new RegExp(P) });
    await link.waitFor();
    await sleep(500);
    await phone.press(link);
    await expect(phone.page.getByRole("heading", { name: /offers £20M/ })).toBeVisible();
    await sleep(1300);
    await phone.press(btn(phone, /^(Counter at|Ask for) /));
    await sleep(900);
    await phone.press(btn(phone, /^Send counter at /));
    await btn(phone, /^Undo/).waitFor();
    undo = Date.now();
    await sleep(2600);
  });

  // The buyer has the offer open, and it changes by itself.
  await laptop.page.evaluate(() => window.scrollTo(0, 0));
  await laptop.glide(980, 560);
  await btn(laptop, /^Accept £/).waitFor({ timeout: 40_000 });
  await shot("accept", async () => {
    await sleep(700);
    await beside(laptop.page.getByText(/countered at/).first());
    await sleep(3000);
    await zoom(laptop, null);
    await laptop.press(btn(laptop, /^Accept £/));
    await sleep(1100);
    await laptop.press(dialog(laptop).getByRole("button", { name: /accept/i }).last());
    await headline(laptop).waitFor();
    await sleep(1300);
  }, { from: Date.now() - 1300 });

  const deal = new URL(laptop.page.url()).pathname;
  await phone.goto(deal, headline(phone));
  await tablet.goto("/agent/pipeline", tablet.page.getByText(P).first());
  await shot("room", async () => {
    await sleep(4200);
    await tablet.press(tablet.page.getByText("£24M", { exact: true }).first()); // his name opens his own page
    await headline(tablet).waitFor();
    await sleep(1500);
  });

  await tablet.page.evaluate(() => window.scrollTo(0, 0));
  await shot("commission", async () => {
    await sleep(900);
    await tablet.press(btn(tablet, "Edit terms"));
    await sleep(400);
    await tablet.type(tablet.page.getByLabel(/^Commission %/), "5");
    await sleep(600);
    await tablet.press(btn(tablet, "Save terms"), { where: 0.6 });
    await expect(headline(tablet)).toHaveText(`${B} is considering your proposal`);
    await tablet.reveal(headline(tablet), 0.4);
    await sleep(900);
  });

  await laptop.page.evaluate(() => window.scrollTo(0, 0));
  await expect(headline(laptop)).toContainText("5.0%");
  await shot("agreecommission", async () => {
    await beside(btn(laptop, "Counter"));
    await sleep(1700);
    await laptop.press(btn(laptop, "Accept proposal"));
    await btn(laptop, "Move on to personal terms").waitFor();
    await sleep(700);
    await laptop.press(btn(laptop, "Move on to personal terms"));
    await expect(headline(laptop)).toContainText("is preparing");
    await sleep(700);
  });

  await tablet.page.evaluate(() => window.scrollTo(0, 0));
  await expect(headline(tablet)).toContainText("Propose");
  await sleep(500);
  await shot("terms", async () => {
    await sleep(500);
    await tablet.press(btn(tablet, "Propose terms"));
    await sleep(300);
    await tablet.type(tablet.page.getByLabel(/^Weekly wage/), "90000");
    await tablet.type(tablet.page.getByLabel(/^Signing bonus/), "500000");
    await tablet.choose(tablet.page.getByLabel("Contract until"), { index: 3 });
    await sleep(700);
    await tablet.press(btn(tablet, `Send to ${B}`));
    await expect(headline(tablet)).toHaveText(`${B} is answering your terms`);
    await tablet.reveal(headline(tablet), 0.4);
    await sleep(700);
  });

  await expect(headline(laptop)).toContainText("£90,000");
  await phone.page.evaluate(() => window.scrollTo(0, 0));
  await expect(headline(phone)).toContainText("answering");
  await shot("private", async () => {
    await sleep(900);
    await laptop.reveal(card(laptop, "Player and agent"), 0.3);
    await phone.reveal(card(phone, "Player and agent"), 0.4);
    await beside(laptop.page.getByText("Signing bonus", { exact: true }).first(), 1.95); // two columns wide
    await sleep(2500);
  });

  await laptop.page.evaluate(() => window.scrollTo(0, 0));
  await sleep(500);
  await shot("paperwork", async () => {
    await sleep(500);
    await laptop.press(btn(laptop, "Accept terms"));
    await btn(laptop, "Move on to paperwork").waitFor();
    await sleep(500);
    await laptop.press(btn(laptop, "Move on to paperwork"));
    const confirm = async (open, yes) => {
      await btn(laptop, open).waitFor();
      await sleep(450);
      await laptop.press(btn(laptop, open), { look: 200 });
      await sleep(450);
      await laptop.press(dialog(laptop).getByRole("button", { name: yes }), { look: 250 });
      await expect(dialog(laptop)).toHaveCount(0);
    };
    await confirm("Mark the agreement signed", "Confirm signed");
    await btn(laptop, "Record medical result").waitFor();
    await sleep(400);
    await laptop.press(btn(laptop, "Record medical result"), { look: 200 });
    await sleep(350);
    await laptop.press(dialog(laptop).getByText("Passed", { exact: true }).first(), { look: 250 });
    await sleep(350);
    await laptop.press(dialog(laptop).getByRole("button", { name: /^Record: / }), { look: 250 });
    await expect(dialog(laptop)).toHaveCount(0);
    await confirm("Mark registration submitted", "Confirm submitted");
    await sleep(1100);
  });

  await phone.goto(deal, btn(phone, "Mark the agreement signed"));
  await shot("sign", async () => {
    await sleep(700);
    await phone.press(btn(phone, "Mark the agreement signed"));
    await sleep(700);
    await phone.press(dialog(phone).getByRole("button", { name: "Confirm signed" }));
    await expect(headline(phone)).toHaveText("Complete the transfer");
    await sleep(1000);
  });

  // The signature reaches the other two pages by itself.
  await btn(laptop, "Complete transfer").waitFor();
  await expect(headline(tablet)).toHaveText("The clubs can now complete the transfer");
  for (const d of [laptop, tablet]) await d.page.evaluate(() => window.scrollTo(0, 0));
  await sleep(500);
  await shot("complete", async () => {
    await sleep(700);
    await laptop.press(btn(laptop, "Complete transfer"));
    await sleep(700);
    await laptop.press(dialog(laptop).getByRole("button", { name: "Complete transfer" }));
    for (const d of [laptop, phone, tablet]) await expect(headline(d)).toHaveText(`${P} joined ${B}`);
    await sleep(2300);
  });

  await laptop.goto("/club", laptop.page.getByText("Transfer budget left"));
  await shot("club", async () => {
    await sleep(500);
    await beside(laptop.page.getByText("Transfer budget left"));
    await sleep(1700);
    await zoom(laptop, null);
    const him = laptop.page.getByText(P).first();
    await laptop.reveal(him, 0.55);
    const b = await laptop.box(him);
    await laptop.glide(b.x + 60, b.y + 12);
    await sleep(1900);
  });
  await sleep(300);
  fs.writeFileSync("out/shots.json", JSON.stringify({ lead: LEAD, shots, viewports: { laptop: laptop.viewport, phone: phone.viewport, tablet: tablet.viewport } }, null, 1));
  console.log("Recorded", Object.fromEntries([laptop, phone, tablet].map((d) => [d.name, d.frames.length])), "frames");
} catch (e) {
  for (const d of [laptop, phone, tablet]) await d.page.screenshot({ path: `out/failed-${d.name}.png` }).catch(() => {});
  console.error(`Stopped: ${e.message}\nWhat each device showed: out/failed-*.png`);
  process.exitCode = 1;
}
await browser.close();
