import { expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
export const headers = { "X-Twiggy": "web" };
export const account = () => ({
  email: "twiggy-e2e-" + randomUUID() + "@example.com",
  password: randomUUID(),
});
export async function session(page: Page, seed = true, city = "Bengaluru") {
  const user = account();
  const registration = await page.request.post("/api/auth/signup", {
    headers,
    data: {
      ...user,
      profile: {
        display_name: "Raj",
        address: "Indiranagar",
        city,
        latitude: city === "Mumbai" ? 19.076 : 12.97,
        longitude: city === "Mumbai" ? 72.878 : 77.59,
        diet: "veg",
        budget: 500,
        allergens: [],
      },
    },
  });
  expect(registration.status()).toBe(201);
  expect(await registration.json()).toEqual({ authenticated: true });
  if (seed) {
    const response = await page.request.post("/api/cart/items", {
      headers,
      data: { dish_id: "D0001" },
    });
    expect(response.ok()).toBeTruthy();
  }
  await page.goto("/");
  await expect(page.getByLabel("Message Genie")).toBeVisible();
  page.on("dialog", async (dialog) => {
    await dialog.accept();
  });
  return user;
}
export async function click(page: Page, name: string | RegExp) {
  await page
    .getByRole("button", { name, exact: true })
    .first()
    .click({ timeout: 15000 });
}
export async function basket(page: Page) {
  const response = await page.request.get("/api/cart");
  expect(response.ok()).toBeTruthy();
  return response.json();
}
