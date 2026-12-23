import { test, expect } from "@playwright/test";
import { session, account, basket, click, headers } from "./live";

test("signup, address, saved preferences, logout and login", async ({
  page,
}) => {
  const user = account();
  await page.goto("/");
  await click(page, "Create account");
  await page.getByLabel("First name").fill("Mira");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password").fill(user.password);
  await click(page, "Create account");
  await page.getByLabel("Street or neighbourhood").fill("Baner");
  await page.getByLabel("City").selectOption("Pune");
  await click(page, "Save address");
  await page.getByLabel("Diet").selectOption("Jain");
  await click(page, "Save preferences");
  await click(page, "Discover");
  await expect(page.getByText("Explore Pune")).toBeVisible();
  await click(page, "Profile");
  await click(page, "Baner ›");
  await page.getByLabel("Street or neighbourhood").fill("Aundh");
  await click(page, "Save address");
  await click(page, "Sign out");
  await expect(page.getByLabel("Email")).toBeVisible();
  expect((await page.request.get("/api/me")).status()).toBe(401);
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password").fill(user.password);
  await click(page, "Sign in");
  await click(page, "Profile");
  await expect(page.getByText("Hi, Mira")).toBeVisible();
  await expect(page.getByText("Aundh ›")).toBeVisible();
  await expect(page.getByText("Jain ›")).toBeVisible();
  expect(await page.evaluate(() => document.cookie)).not.toContain(
    "twiggy_session",
  );
});

test("real approval, confirmation, tracking, cancellation and reorder", async ({
  page,
}) => {
  await session(page);
  await page.getByLabel("Message Genie").fill("make it two");
  await click(page, "Send message");
  await click(page, "Stage cart");
  await click(page, "Review order · ₹686");
  await click(page, "Approve once");
  await click(page, "Yes, place order · ₹686");
  await click(page, "Cancel order");
  await click(page, "Yes, cancel order");
  await expect(page.getByText("Order cancelled")).toBeVisible();
  await page.reload();
  await click(page, "Orders");
  await expect(page.getByText("Cancelled", { exact: true })).toBeVisible();
  await click(page, "Order again");
  await expect(
    page.getByRole("heading", { name: "Cart", exact: true }),
  ).toBeVisible();
  expect((await basket(page)).total_paise).toBe(68600);
});
test("large order requires another confirmation", async ({ page }) => {
  await session(page);
  await page.getByLabel("Message Genie").fill("Make it 10");
  await click(page, "Send message");
  await click(page, "Stage cart");
  await click(page, "Review order · ₹3430");
  await click(page, "Approve once");
  await click(page, "Yes, place order · ₹3430");
  await expect(page.getByText("Extra confirmation")).toBeVisible();
  expect(await (await page.request.get("/api/orders")).json()).toHaveLength(0);
  await click(page, "Confirm ₹3430 order");
  await expect(
    page.getByRole("heading", { name: "Order status" }),
  ).toBeVisible();
});
test("mobile restaurant switch and profile update", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await session(page);
  await click(page, "Discover");
  const menus = await (await page.request.get("/api/restaurants/menus")).json();
  const target = menus.find(
    (m: {
      restaurant: { restaurant_id: string };
      items: { eligible: boolean }[];
    }) =>
      m.restaurant.restaurant_id !== "R001" && m.items.some((d) => d.eligible),
  );
  await page
    .locator("article")
    .filter({ hasText: target.restaurant.name })
    .first()
    .getByText("Add +")
    .click();
  await click(page, "Replace cart");
  await expect(
    page.getByRole("heading", { name: "Cart", exact: true }),
  ).toBeVisible();
  expect((await basket(page)).restaurant.restaurant_id).toBe(
    target.restaurant.restaurant_id,
  );
  await click(page, "Profile");
  await click(page, "Vegetarian ›");
  await page.getByLabel("Dairy").check();
  await click(page, "Save preferences");
  await expect(page.getByText("Preferences saved.")).toBeVisible();
  expect(
    (await (await page.request.get("/api/me")).json()).allergens,
  ).toContain("dairy");
});
test("cart collapse and chat use persisted quantities", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 650 });
  await session(page);
  await click(page, "Collapse cart");
  await expect(page.locator("aside")).toHaveCount(0);
  await page.locator(".cart-toggle").click();
  await page
    .locator("aside")
    .getByRole("button", { name: /Decrease/ })
    .click();
  await expect(page.locator("aside")).toHaveCount(0);
  await click(page, "Spicy");
  await click(page, "Add +");
  await expect(page.locator("aside")).toBeVisible();
  await click(page, "Less spicy");
  await click(page, "New chat");
  await expect(page.getByLabel("Message Genie")).toBeFocused();
  expect((await basket(page)).items).toHaveLength(1);
});
test("ordering controls remain accessible across screen sizes", async ({
  page,
}) => {
  await session(page);
  for (const [width, height] of [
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
    [1920, 1080],
  ]) {
    await page.setViewportSize({ width, height });
    const bounds = await page.evaluate(() => {
      const rect = (selector: string) =>
        document.querySelector(selector)!.getBoundingClientRect();
      return {
        width: document.documentElement.scrollWidth,
        choices: rect(".opts").bottom,
        message: rect(".ask").top,
        send: rect(".send").bottom,
      };
    });
    expect(bounds.width, String(width)).toBeLessThanOrEqual(width);
    expect(bounds.choices, String(width)).toBeLessThanOrEqual(bounds.message);
    if (width >= 1024) expect(bounds.send).toBeLessThanOrEqual(height);
    await expect(
      page.getByRole("button", { name: /Cart \(1\)|Review order · ₹343/ }),
    ).toBeVisible();
  }
});
test("expired session, stale cart and untrusted origins", async ({ page }) => {
  await session(page);
  const forbidden = await page.request.delete("/api/cart", {
    headers: { ...headers, Origin: "https://other.invalid" },
  });
  expect(forbidden.status()).toBe(403);
  const changed = await page.request.post("/api/cart/items", {
    headers,
    data: { dish_id: "D0005" },
  });
  expect(changed.status()).toBe(422);
  const removed = await page.request.delete("/api/cart", { headers });
  expect(removed.ok()).toBeTruthy();
  await page
    .locator("aside")
    .getByRole("button", { name: /Decrease/ })
    .click();
  await expect(
    page.getByText("Refresh your cart before editing"),
  ).toBeVisible();
  await expect(page.getByText("Your cart is empty")).toBeVisible();
  await page.context().clearCookies();
  await click(page, "Orders");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.getByText("Please sign in again.")).toBeVisible();
});
