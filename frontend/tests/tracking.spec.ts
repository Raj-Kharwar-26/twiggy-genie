import { test, expect, type Page } from "@playwright/test";
import { session, click, headers } from "./live";

async function placeInChat(page: Page) {
  await session(page);
  await page.getByLabel("Message Genie").fill("checkout");
  await click(page, "Send message");
  await click(page, "Yes");
  const tracker = page.getByRole("region", { name: "Live orders" });
  await expect(tracker).toContainText("Order placed");
  return tracker;
}

test("chat receives the full simulator lifecycle without refreshing or polling", async ({page}) => {
  test.setTimeout(120000);
  const requests: string[] = [];
  page.on("request", request => requests.push(new URL(request.url()).pathname));
  const stream = page.waitForResponse(response => response.url().endsWith("/events"));
  const tracker = await placeInChat(page);
  const response = await stream;
  expect(response.headers()["content-type"]).toContain("text/event-stream");
  const draft = page.getByLabel("Message Genie");
  await draft.fill("keep this draft");
  for (const width of [320, 768, 1366]) {
    await page.setViewportSize({width,height:700});
    await expect(tracker).toBeInViewport();
    await expect(draft).toBeInViewport();
    expect(await tracker.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  }
  for (const status of ["Accepted", "Preparing your food", "Out for delivery", "Delivered"]) {
    await expect(tracker).toContainText(status, { timeout: 25000 });
  }
  expect(requests.filter(path => path.endsWith("/events"))).toHaveLength(1);
  expect(requests.some(path => path.endsWith("/track"))).toBe(false);
  await expect(draft).toHaveValue("keep this draft");
  await click(page, "Dismiss order update");
  await expect(tracker).toHaveCount(0);
});

test("chat picks up cancellation outside chat and closes the stream", async ({page}) => {
  const tracker = await placeInChat(page);
  const [order] = await (await page.request.get("/api/orders")).json();
  await page.reload();
  await expect(tracker).toContainText(order.order_id.slice(0,8));
  const result = await page.request.post("/api/orders/" + order.order_id + "/cancel", {headers, data:{}});
  expect(result.ok()).toBeTruthy();
  await expect(tracker).toContainText("Order cancelled");
  const url = "/api/orders/" + order.order_id + "/events";
  const snapshot = await page.request.get(url);
  const cursor = (await snapshot.text()).match(/^id: (\d+)$/m)?.[1];
  expect(cursor).toBeTruthy();
  const resumed = await page.request.get(url,{headers:{"Last-Event-ID":cursor!}});
  expect(resumed.status()).toBe(204);
  await tracker.locator(".live-detail").click();
  await expect(page.getByRole("heading",{name:"Order cancelled"})).toBeVisible();
});

test("revoking a session closes live tracking and clears the chat", async ({page}) => {
  const opened = page.waitForResponse(response => response.url().endsWith("/events"));
  await placeInChat(page);
  await opened;
  const logout = await page.request.post("/api/auth/logout",{headers});
  expect(logout.ok()).toBeTruthy();
  await expect(page.getByRole("heading",{name:"Sign in"})).toBeVisible();
  await expect(page.getByRole("region",{name:"Live orders"})).toHaveCount(0);
});
