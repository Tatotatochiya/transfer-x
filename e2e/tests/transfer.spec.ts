import { expect, type Page } from "@playwright/test";

import { SETS, signIn, test, type Person } from "./people";

/**
 * One transfer from listing to completion, in the browser, by the three people
 * who make it happen. The selling and buying clubs answer the offer in Lite;
 * everything else is in the full app. It runs once on desktop and once on a
 * phone (playwright.config.ts).
 *
 * Clicks are real ones: Playwright refuses to click a button that something
 * else covers, which is how the phone tabs hid "Make an offer" (R-09).
 */
test("a transfer goes from listing to completion", async ({ browser, problems }, info) => {
  const { buyer: B, seller: S, agent: A, player: P } = SETS[info.project.name as keyof typeof SETS];
  const buyer = await signIn(browser, info, "buyer", problems);
  const seller = await signIn(browser, info, "seller", problems);
  const agent = await signIn(browser, info, "agent", problems);

  const headline = (page: Page) => page.locator("#deal-status-headline");
  const press = (page: Page, name: string | RegExp) => page.getByRole("button", { name }).click();
  /** Press a button, then the one that confirms it in the dialog. */
  const pressAndConfirm = async (page: Page, name: string, confirm: string) => {
    await press(page, name);
    await page.getByRole("dialog").getByRole("button", { name: confirm }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  };
  const openPlayer = async (who: Person) => {
    await who.open("/players/market");
    await who.page.getByRole("searchbox", { name: "Search players" }).fill(P);
    await who.page.getByRole("link", { name: P }).first().click();
    await expect(who.page.getByRole("heading", { name: P }).first()).toBeVisible();
  };

  await test.step("The seller lists the player", async () => {
    await openPlayer(seller);
    await press(seller.page, "List for sale");
    const form = seller.page.getByRole("dialog");
    await form.getByLabel(/^Guide price/).fill("24000000");
    await form.getByRole("button", { name: "List player" }).click();
    await expect(form).toHaveCount(0);
    await expect(seller.page.getByRole("link", { name: "View listing" }).first()).toBeVisible();
  });

  await test.step("The buyer makes an offer", async () => {
    await openPlayer(buyer);
    await buyer.page.getByRole("link", { name: "Make an offer" }).click();
    await buyer.page.getByLabel(/fee/i).first().fill("20000000");
    await pressAndConfirm(buyer.page, "Submit offer", "Send offer");
    await expect(buyer.page.getByText(/20,000,000/).first()).toBeVisible();
  });

  await test.step("The seller counters in Lite", async () => {
    await seller.open("/lite");
    await press(seller.page, /Answer offers/);
    await seller.page.getByRole("link", { name: new RegExp(P) }).click();
    await expect(seller.page.getByRole("heading", { name: new RegExp(`offers £20M for ${P}`) })).toBeVisible();
    await press(seller.page, /^(Counter at|Ask for) /);
    await press(seller.page, /^Send counter at /);
    // Held for ten seconds so it can be undone, then sent.
    await expect(seller.page.getByRole("button", { name: /^Undo/ })).toBeVisible();
    await expect(seller.page.getByRole("link", { name: "See the full offer" })).toBeVisible({ timeout: 40_000 });
  });

  let deal = "";
  await test.step("The buyer accepts the counter in Lite", async () => {
    await buyer.open("/lite/offers");
    await buyer.page.getByRole("link", { name: new RegExp(P) }).click();
    await press(buyer.page, /^Accept £/);
    await press(buyer.page, /^Yes, accept £/);
    await buyer.page.getByRole("link", { name: "Open the deal" }).click({ timeout: 40_000 });
    await expect(headline(buyer.page)).toContainText(A);
    deal = new URL(buyer.page.url()).pathname;
  });

  await test.step("The agent asks for a commission and the buyer agrees", async () => {
    await agent.open("/agent/pipeline");
    await expect(agent.page.getByText(P).first()).toBeVisible();
    await agent.open(deal);
    await expect(headline(agent.page)).toHaveText("Propose your commission");
    await press(agent.page, "Edit terms");
    await agent.page.getByLabel(/^Commission %/).fill("5");
    await press(agent.page, "Save terms");
    await expect(headline(agent.page)).toHaveText(`${B} is considering your proposal`);

    await buyer.open(deal);
    await press(buyer.page, "Accept proposal");
    await press(buyer.page, "Move on to personal terms");
    await expect(headline(buyer.page)).toHaveText(`${A} is preparing ${P}'s personal terms`);
  });

  await test.step("The agent proposes personal terms and the buyer agrees", async () => {
    await agent.open(deal);
    await press(agent.page, "Propose terms");
    await agent.page.getByLabel(/^Weekly wage/).fill("90000");
    await agent.page.getByLabel(/^Signing bonus/).fill("500000");
    await agent.page.getByLabel("Contract until").selectOption({ index: 3 });
    await press(agent.page, `Send to ${B}`);
    await expect(headline(agent.page)).toHaveText(`${B} is answering your terms`);

    await buyer.open(deal);
    await expect(headline(buyer.page)).toContainText("£90,000");
    await press(buyer.page, "Accept terms");
    await press(buyer.page, "Move on to paperwork");
  });

  await test.step("Both clubs finish the paperwork", async () => {
    await pressAndConfirm(buyer.page, "Mark the agreement signed", "Confirm signed");
    await press(buyer.page, "Record medical result");
    const medical = buyer.page.getByRole("dialog");
    await medical.getByRole("radio", { name: /passed/i }).click();
    await medical.getByRole("button", { name: /^Record: / }).click();
    await expect(medical).toHaveCount(0);
    await pressAndConfirm(buyer.page, "Mark registration submitted", "Confirm submitted");
    await expect(buyer.page.getByText(`Waiting on ${S}`).first()).toBeVisible();

    await seller.open(deal);
    await pressAndConfirm(seller.page, "Mark the agreement signed", "Confirm signed");
  });

  await test.step("The buyer completes the transfer", async () => {
    await buyer.open(deal);
    await pressAndConfirm(buyer.page, "Complete transfer", "Complete transfer");
    await expect(headline(buyer.page)).toHaveText(`${P} is a ${B} player`);
  });

  await test.step("Everyone sees where he plays now", async () => {
    for (const who of [seller, agent]) {
      await who.open(deal);
      await expect(headline(who.page)).toHaveText(`${P} joined ${B}`);
    }
    await buyer.open("/club");
    await expect(buyer.page.getByText(P).first()).toBeVisible();
    await openPlayer(seller);
    await expect(seller.page.getByText(B).first()).toBeVisible();
  });
});
