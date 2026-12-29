// A device someone is using: a signed-in page, its recording, and hands that
// move at a person's pace. Laptops get an eased mouse cursor, phones and
// tablets a touch dot. The overlays are added to the page here, never to the app.
import fs from "node:fs";

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ease = (t) => t * t * t * (t * (t * 6 - 15) + 10); // minimum jerk: how a hand moves

function overlay(touch) {
  const add = () => {
    if (document.getElementById("demo-hand")) return;
    const el = document.createElement("div");
    el.id = "demo-hand";
    el.setAttribute("aria-hidden", "true");
    el.style.cssText = "position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;will-change:transform;";
    const ring = (size, css) => `<i style="position:absolute;left:${-size / 2}px;top:${-size / 2}px;width:${size}px;height:${size}px;border-radius:50%;${css}"></i>`;
    el.innerHTML = touch
      ? ring(44, "background:rgba(32,96,190,.28);box-shadow:0 0 0 1.5px rgba(32,96,190,.55);opacity:0;transform:scale(.6)") + ring(44, "border:2px solid rgba(32,96,190,.7);box-sizing:border-box;opacity:0")
      : ring(34, "border:2px solid rgba(32,96,190,.8);box-sizing:border-box;opacity:0") +
        `<svg width="24" height="28" viewBox="0 0 24 28" style="position:absolute;left:-3px;top:-2px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.35))"><path d="M3 2v19.5l5.2-4.7 3.4 8 3.6-1.5-3.4-7.8H19z" fill="#14171f" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
    document.documentElement.append(el);
    const [a, b] = el.querySelectorAll("i");
    const at = (x, y) => { el.style.transform = `translate(${x}px,${y}px)`; try { sessionStorage.setItem("demo-hand", JSON.stringify([x, y])); } catch { /* storage off */ } };
    const pulse = (i) => i.animate([{ opacity: 0.9, transform: "scale(.5)" }, { opacity: 0, transform: "scale(1.7)" }], { duration: 520, easing: "ease-out" });
    let last = [640, 420];
    try { last = JSON.parse(sessionStorage.getItem("demo-hand")) ?? last; } catch { /* storage off */ }
    at(...last);
    window.demoHand = touch
      ? { at, down: (x, y) => { at(x, y); a.animate([{ opacity: 0, transform: "scale(.6)" }, { opacity: 1, transform: "scale(1)" }], { duration: 140, fill: "forwards" }); },
          up: (tapped) => { if (tapped) pulse(b); a.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 260, fill: "forwards" }); } }
      : { at, pulse: () => pulse(a) };
    if (!touch) {
      window.addEventListener("mousemove", (e) => at(e.clientX, e.clientY), true);
      window.addEventListener("mousedown", () => pulse(a), true);
    }
  };
  if (document.documentElement) add(); else document.addEventListener("readystatechange", add, { once: true });
}

/** Scroll whatever holds the element, eased, until it sits `where` down the visible part. */
function scrollPlan([el, where]) {
  let box = el.parentElement;
  while (box && box !== document.body && !(box.scrollHeight > box.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(box).overflowY))) box = box.parentElement;
  const page = !box || box === document.body || box === document.documentElement;
  const scroller = page ? document.scrollingElement : box;
  const top = page ? 0 : box.getBoundingClientRect().top, height = page ? innerHeight : box.clientHeight;
  const r = el.getBoundingClientRect();
  const want = scroller.scrollTop + r.top + r.height / 2 - top - height * where;
  const to = Math.max(0, Math.min(want, scroller.scrollHeight - scroller.clientHeight));
  window.demoScroller = scroller;
  return { from: scroller.scrollTop, to };
}

export class Device {
  static async open(browser, name, { viewport, touch }, origin, out) {
    const context = await browser.newContext({
      viewport, deviceScaleFactor: 2, isMobile: touch, hasTouch: touch, baseURL: origin, locale: "en-GB", timezoneId: "Europe/London",
    });
    context.setDefaultTimeout(20_000);
    await context.route("**/demo-assets/*.svg", (r) => r.fulfill({ contentType: "image/svg+xml", body: fs.readFileSync(`assets/${new URL(r.request().url()).pathname.split("/").pop()}`) }));
    await context.addInitScript(overlay, touch);
    const d = new Device();
    Object.assign(d, { name, touch, viewport, page: await context.newPage(), frames: [], dir: `${out}/${name}`, hand: { x: 640, y: 420 } });
    fs.mkdirSync(d.dir, { recursive: true });
    d.page.on("pageerror", (e) => console.log(`  ! ${name}: ${e.message}`));
    return d;
  }

  /** Every painted frame, at double resolution, named by the moment it was painted. */
  async record() {
    this.cdp = await this.page.context().newCDPSession(this.page);
    this.cdp.on("Page.screencastFrame", ({ data, metadata, sessionId }) => {
      const at = Math.round(metadata.timestamp * 1000);
      this.frames.push(at);
      fs.promises.writeFile(`${this.dir}/${at}.jpg`, Buffer.from(data, "base64"));
      this.cdp.send("Page.screencastFrameAck", { sessionId }).catch(() => {});
    });
    await this.cdp.send("Page.startScreencast", { format: "jpeg", quality: 90 });
  }

  /** Off camera: load an address and let it settle. */
  async goto(path, ready) {
    await this.page.goto(path);
    if (ready) await ready.waitFor();
    await this.page.waitForLoadState("networkidle").catch(() => {});
    await sleep(500);
  }

  async box(target) {
    await target.waitFor();
    const b = await target.boundingBox();
    if (!b) throw new Error(`${this.name}: nothing to point at`);
    return b;
  }

  async glide(x, y) {
    const from = this.hand, far = Math.hypot(x - from.x, y - from.y);
    if (far < 2) return;
    const ms = 380 + Math.min(620, far * 0.9), t0 = Date.now(), bend = Math.min(40, far * 0.06);
    for (;;) {
      const t = Math.min(1, (Date.now() - t0) / ms), k = ease(t), arc = Math.sin(Math.PI * k) * bend;
      await this.page.mouse.move(from.x + (x - from.x) * k, from.y + (y - from.y) * k - arc);
      if (t === 1) break;
      await sleep(12);
    }
    this.hand = { x, y };
  }

  /** Bring something into view the way a person would. `where`: 0 top, 1 bottom. */
  async reveal(target, where = 0.5) {
    await target.waitFor();
    const plan = await target.evaluate((el, [fn, w]) => new Function(`return (${fn})`)()([el, w]), [scrollPlan.toString(), where]);
    const by = plan.to - plan.from;
    if (Math.abs(by) < 6) return;
    const ms = Math.min(1500, 600 + Math.abs(by) * 0.9);
    // A thumb pushes the page the other way; a wheel leaves the cursor where it is.
    await this.page.evaluate(({ plan, ms, touch, w, h }) => new Promise((done) => {
      const t0 = performance.now(), ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
      const by = plan.to - plan.from, drag = Math.sign(by) * Math.min(h * 0.32, Math.abs(by)), x = w * 0.72, y0 = h * 0.56 + drag / 2;
      if (touch) window.demoHand.down(x, y0);
      const step = (now) => {
        const t = Math.min(1, (now - t0) / ms);
        window.demoScroller.scrollTop = plan.from + by * ease(t);
        if (touch) window.demoHand.at(x, y0 - drag * ease(t));
        if (t < 1) requestAnimationFrame(step); else { if (touch) window.demoHand.up(false); done(); }
      };
      requestAnimationFrame(step);
    }), { plan, ms, touch: this.touch, w: this.viewport.width, h: this.viewport.height });
    await sleep(260);
  }

  /** Click or tap, after looking at it. Fails if something else covers it. */
  async press(target, { look = 320, where } = {}) {
    await target.waitFor();
    const seen = await target.evaluate((el) => {
      const r = el.getBoundingClientRect(), hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
      return r.top > 70 && r.bottom <= innerHeight && !!hit && (el.contains(hit) || hit.contains(el));
    });
    if (!seen || where != null) await this.reveal(target, where ?? 0.6);
    const b = await this.box(target), x = b.x + Math.min(b.width / 2, 160), y = b.y + b.height / 2;
    const clear = await target.evaluate((el, [x, y]) => { const hit = document.elementFromPoint(x, y); return !!hit && (el.contains(hit) || hit.contains(el)); }, [x, y]);
    if (!clear) throw new Error(`${this.name}: something covers what should be pressed (${await target.innerText().catch(() => "")})`);
    if (this.touch) {
      await sleep(look);
      await this.page.evaluate(([x, y]) => window.demoHand.down(x, y), [x, y]);
      await sleep(150);
      await this.page.evaluate(() => window.demoHand.up(true));
      await this.page.touchscreen.tap(x, y);
    } else {
      await this.glide(x, y);
      await sleep(look * 0.6);
      await this.page.mouse.down();
      await sleep(80);
      await this.page.mouse.up();
    }
  }

  async type(field, text, want = text) {
    await this.press(field);
    await sleep(250);
    for (const c of text) { await this.page.keyboard.type(c); await sleep(70 + Math.random() * 70); }
    const got = (await field.inputValue()).replace(/,/g, "");
    if (got !== want) throw new Error(`${this.name}: typed ${text}, the field has ${got}`);
  }

  /** A native list doesn't show in a recording, so only its value is seen changing. */
  async choose(select, option) {
    await this.press(select);
    await sleep(350);
    await select.selectOption(option);
    await this.page.keyboard.press("Escape").catch(() => {});
  }
}
