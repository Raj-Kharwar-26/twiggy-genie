import { session } from "./live";
import { test, expect } from "@playwright/test";

test("live screen states fit mobile, tablet, laptop and desktop", async ({
  page,
}) => {
  test.setTimeout(300000);
  const sizes = [
    [320, 568],
    [390, 844],
    [500, 900],
    [680, 900],
    [768, 1024],
    [820, 1180],
    [1024, 768],
    [1280, 720],
    [1366, 650],
    [1440, 900],
    [1536, 780],
    [1704, 770],
    [1920, 1080],
  ];
  const seen = new Set<string>();
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const click = async (name: string) =>
    page
      .getByRole("button", { name, exact: true })
      .first()
      .click({ timeout: 15000 });
  const ask = async (q: string) => {
    await page.getByLabel("Message Genie").fill(q);
    await click("Send message");
  };
  async function check(label: string, marker = label) {
    await expect(page.getByText(marker, { exact: true }).first()).toBeVisible();
    seen.add(label);
    for (const [width, height] of sizes) {
      await page.setViewportSize({ width, height });
      const problems = await page.evaluate(() => {
        const issues: string[] = [];
        const card = document.querySelector(".sheet")?.getBoundingClientRect();
        if (card) {
          const header = document
            .querySelector("header")!
            .getBoundingClientRect();
          const footer = document
            .querySelector("footer")!
            .getBoundingClientRect();
          const above = card.top - header.bottom;
          const below = footer.top - card.bottom;
          if (Math.abs(above - below) > 2 || Math.min(above, below) < 10)
            issues.push("card vertical spacing");
          if (
            Math.abs(
              card.left + card.right - document.documentElement.clientWidth,
            ) > 2
          )
            issues.push("card horizontal alignment");
        }
        const shell = document.querySelector("#tg")!.getBoundingClientRect();
        if (
          shell.left !== 0 ||
          shell.width !== document.documentElement.clientWidth
        )
          issues.push("page does not span the viewport");
        if (document.documentElement.scrollWidth > innerWidth)
          issues.push("horizontal scroll");
        for (const e of document.querySelectorAll<HTMLElement>(
          "button,input,select,h1,h2,.info,.line,.ask,.sheet,.conversation,article",
        )) {
          const r = e.getBoundingClientRect();
          if (!r.width || !r.height) continue;
          if (
            r.left < -1 ||
            r.right > innerWidth + 1 ||
            e.scrollWidth > e.clientWidth + 2
          )
            issues.push(e.className + ":" + e.textContent?.slice(0, 24));
        }
        const chat = document.querySelector(".conversation"),
          form = document.querySelector(".ask");
        if (
          chat &&
          form &&
          chat.getBoundingClientRect().bottom > form.getBoundingClientRect().top
        )
          issues.push("chat overlap");
        return issues;
      });
      if (problems.length)
        errors.push(label + " " + width + " " + problems.join(","));
    }
  }
  await page.addInitScript(() => {
    Object.defineProperty(window, "SpeechRecognition", {value: class { start() {} abort() {} }});
  });
  await session(page);
  await click("Spicy");
  await check("Genie", "Chat with Genie");
  await click("Discover");
  await check("Discover", "Explore Bengaluru");
  await page.locator("article .name").first().click();
  const shop = await page
    .getByRole("button", { name: /View menu/ })
    .innerText();
  await check("Dish details", shop);
  await click(shop);
  await check("Restaurant", shop.split(" · ")[0]);
  await click("Edit");
  await check("Cart");
  await click("Start a group order");
  await check("Group order");
  await click("Genie");
  await click("Voice order");
  await check("Voice order", "Listening…");
  await click("Stop voice chat");
  await ask("something nice");
  await check("Clarification", "Would you like something spicy or mild?");
  await ask("pizza under ₹1");
  await check(
    "No matches",
    "No matching dishes. Try a different dish or price.",
  );
  await ask("Make it 10");
  await click("Stage cart");
  await click("Review order · ₹3430");
  await check("Budget approval");
  await click("Approve once");
  await check("Review order");
  await click("Yes, place order · ₹3430");
  await check("Extra confirmation");
  await click("Confirm ₹3430 order");
  await check("Tracking", "Order status");
  await click("Cancel order");
  await check("Cancel", "Keep order");
  await click("Yes, cancel order");
  await check("Cancelled", "Order cancelled");
  await click("View orders");
  await check("Orders", "Cancelled");
  await click("Cancelled");
  await check("History detail", "Order cancelled");
  await click("Cart (0)");
  await check("Empty cart", "Your cart is empty");
  await click("Profile");
  await check("Profile", "Hi, Raj");
  await click("Indiranagar ›");
  await check("Address");
  await click("Save address");
  await click("Vegetarian ›");
  await check("Food preferences");
  await page.getByLabel("Usual budget in ₹").fill("1");
  await click("Save preferences");
  await click("Orders");
  await click("Order again");
  await check("Allergy check");
  await click("Profile");
  await click("Sign out");
  await check("Sign in");
  await click("Create account");
  await check("Create account");
  expect(seen.size).toBe(24);
  expect(errors).toEqual([]);
});
