// Draws what stays still: a branded canvas for each shot, with its caption and
// empty device frames, and the opening and closing cards frame by frame. The
// app's own stylesheet supplies the font and colours.
import fs from "node:fs";
import { createRequire } from "node:module";

const { chromium } = createRequire("/e2e/")("@playwright/test");
const { shots } = JSON.parse(fs.readFileSync("script.json", "utf8"));
const layouts = JSON.parse(fs.readFileSync("layouts.json", "utf8"));
const OUT = "out/stills";
const PEOPLE = { laptop: ["Meridian FC", "Buying club"], tablet: ["Daniel Reeve", "Agent"], phone: ["Castlebrook United", "Selling club"] };
const STEPS = Math.max(...shots.map((s) => s.step ?? 0));

const mark = (h, open = 1) => `<svg width="${h * 1.25}" height="${h}" viewBox="0 0 50 40" style="overflow:visible"><g opacity="${open}"><path transform="translate(${(open - 1) * 26} 0)" d="M3 8.5h25.5V2.5L46 13 28.5 23.5v-6H3z" fill="#14171f"/><path transform="translate(${(1 - open) * 26} 0)" d="M47 31.5H21.5v6L4 27l17.5-10.5v6H47z" fill="#0b7a69"/></g></svg>`;
const logo = (h, open = 1) => `<div style="display:flex;align-items:center;gap:${h * 0.4}px">${mark(h, open)}<i style="width:${Math.max(2, h / 26)}px;height:${h}px;background:var(--input-border)"></i><b style="font-size:${h * 0.77}px;font-weight:800;letter-spacing:-.02em;line-height:1">Transfer<span style="color:#0b7a69">Ex</span></b></div>`;
const at = (x, y, w, h, css, html = "") => `<div style="position:absolute;left:${x}px;top:${y}px;width:${w}px;height:${h}px;${css}">${html}</div>`;

const SHELL = "background:#1b1f29;box-shadow:0 0 0 1px #0b0d12, 0 30px 60px -18px rgba(20,23,31,.35), 0 8px 18px rgba(20,23,31,.12);";
function frame({ device, x, y, w, h, r }) {
  if (device === "laptop") {
    const p = w * 0.0105, lip = w * 0.024, wide = w * 0.022;
    return at(x - p, y - p * 1.5, w + 2 * p, h + p * 2.9, `${SHELL}border-radius:${r + p}px ${r + p}px 0 0;`)
      + at(x - p - wide, y + h + p * 1.4, w + 2 * (p + wide), lip, "background:linear-gradient(#dfe3ea,#b6bdc9);border-radius:2px 2px 14px 14px;box-shadow:0 18px 30px -10px rgba(20,23,31,.35);")
      + at(x + w * 0.44, y + h + p * 1.4, w * 0.12, lip * 0.34, "background:#a3abb9;border-radius:0 0 8px 8px;");
  }
  const p = device === "phone" ? w * 0.03 : w * 0.02;
  return at(x - p, y - p, w + 2 * p, h + 2 * p, `${SHELL}border-radius:${r + p}px;`);
}

const progress = (step, x, y) => at(x, y, 400, 60, "", `<div style="font-size:20px;color:var(--text-muted);margin-bottom:12px">Step ${step} of ${STEPS}</div><div style="display:flex;gap:6px">${
  Array.from({ length: STEPS }, (_, i) => `<i style="width:34px;height:8px;background:${i + 1 < step ? "var(--text-secondary)" : i + 1 === step ? "var(--accent)" : "var(--border)"}"></i>`).join("")}</div>`);

function canvas(s) {
  const devices = layouts[s.layout], one = devices.length === 1;
  let html = at(72, 60, 400, 40, "", logo(34)) + devices.map(frame).join("");
  if (one) {
    html += at(s.layout === "phone" ? 400 : 72, 340, 390, 420, "", `
      <div style="font-size:26px;font-weight:700;line-height:34px">${s.who}</div>
      <div style="font-size:22px;line-height:32px;color:var(--text-muted)">${s.role}</div>
      <div style="font-size:44px;font-weight:800;letter-spacing:-.02em;line-height:52px;margin-top:34px">${s.title}</div>
      <div style="font-size:24px;line-height:36px;color:var(--text-secondary);margin-top:18px">${s.note}</div>`);
  } else {
    html += at(72, 118, 1300, 60, "font-size:46px;font-weight:800;letter-spacing:-.02em;line-height:60px", s.title);
    const base = Math.max(...devices.map((d) => d.y + d.h));
    for (const d of devices) {
      const [who, role] = PEOPLE[d.device];
      html += at(d.x - 40, base + 42, d.w + 80, 68, "text-align:center;font-size:24px;line-height:34px;white-space:nowrap", `<b style="font-weight:700">${who}</b><br><span style="color:var(--text-muted)">${role}</span>`);
    }
  }
  return html + progress(s.step, 72, 988);
}

const ease = (t) => 1 - (1 - Math.min(1, Math.max(0, t))) ** 3;
const rise = (t, from, len = 0.7) => { const k = ease((t - from) / len); return `opacity:${k};transform:translateY(${(1 - k) * 18}px);`; };
const middle = (html) => at(0, 0, 1920, 1080, "display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;", html);
const CARDS = {
  intro: (t) => middle(`<div style="${rise(t, 0.05, 0.5)}">${logo(104, ease((t - 0.1) / 0.9))}</div>
    <div style="font-size:44px;line-height:60px;font-weight:600;margin-top:64px;${rise(t, 0.9)}">A transfer, from listing to completion</div>
    <div style="font-size:28px;line-height:40px;color:var(--text-secondary);margin-top:18px;${rise(t, 1.5)}">The selling club, the buying club and the agent, on their own devices</div>`),
  outro: (t) => middle(`<div style="${rise(t, 0.05, 0.6)}">${logo(104)}</div>
    <div style="font-size:44px;line-height:60px;font-weight:600;margin-top:64px;${rise(t, 0.5)}">Every side of the transfer, in one place</div>
    <div style="font-size:22px;line-height:34px;color:var(--text-muted);margin-top:56px;${rise(t, 1.1)}">The clubs, people and figures in this demo are invented.</div>`),
};
const CARD_SECONDS = 2.4; // moving for this long, then still

fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
await page.goto("http://localhost:5173/login");
await page.getByRole("button", { name: "Sign in", exact: true }).waitFor();
const draw = (html) => page.evaluate((h) => {
  document.body.style.cssText = "margin:0;overflow:hidden;background:var(--page);color:var(--text)";
  document.body.innerHTML = `<div style="position:relative;width:1920px;height:1080px;background:var(--page);font-variant-numeric:tabular-nums">${h}</div>`;
  return document.fonts.ready.then(() => null);
}, html);
for (const s of shots.filter((x) => x.layout)) { await draw(canvas(s)); await page.screenshot({ path: `${OUT}/${s.id}.png` }); }
for (const id of Object.keys(CARDS)) for (let i = 0; i < CARD_SECONDS * 30; i++) {
  await draw(CARDS[id](i / 30));
  await page.screenshot({ path: `${OUT}/${id}-${String(i).padStart(3, "0")}.png` });
}
await browser.close();
console.log("Drew", fs.readdirSync(OUT).length, "stills");
