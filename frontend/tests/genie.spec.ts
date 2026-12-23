import {test,expect} from "@playwright/test";
import {session,click,basket,headers} from "./live";

test("time-based suggestions appear in chat", async ({page}) => {
  await session(page,false);
  await click(page,"What should I eat now?");
  const latest = page.locator(".turn").last();
  await expect(latest.locator("h2")).toContainText(/breakfast|lunch|snack|dinner/, {timeout:30000});
  expect((await basket(page)).items).toHaveLength(0);
});

test("swap the named cart line and recall a previous meal in a new chat", async ({page}) => {
  test.setTimeout(120000);
  await session(page,false);
  const profile = await page.request.patch("/api/me/profile",{headers,data:{budget:1500}});
  expect(profile.ok()).toBeTruthy();
  for (const dish_id of ["D0458","D0452"]) {
    const response = await page.request.post("/api/cart/items",{headers,data:{dish_id}});
    expect(response.ok()).toBeTruthy();
  }
  await page.reload();
  const say = async (text:string) => {
    await page.getByLabel("Message Genie").fill(text);
    await click(page,"Send message");
  };
  const latest = page.locator(".turn").last();
  await say("swap the paneer for something less spicy");
  await expect(latest).toContainText("Chilli Paneer");
  await click(page,"Swap");
  await expect(latest).toContainText("Ready to review");
  const cart = await basket(page);
  expect(cart.items).toHaveLength(2);
  expect(cart.items).toContainEqual(expect.objectContaining({dish_id:"D0452"}));
  expect(cart.items).not.toContainEqual(expect.objectContaining({dish_id:"D0458"}));
  await say("checkout");
  await click(page,"Yes");
  await expect(latest).toContainText("placed");
  await page.reload();
  await click(page,"My usual");
  await expect(latest).toContainText("From your past orders");
  await expect(latest.locator("article")).toHaveCount(2);
  expect((await basket(page)).items).toHaveLength(0);
  await click(page,"Add +");
  await expect(latest).toContainText("Ready to review");
  expect((await basket(page)).items).toHaveLength(1);
  expect(await (await page.request.get("/api/orders")).json()).toHaveLength(1);
});

test("Mumbai price range and unverified onion and mirch allergies",async({page})=>{
  await session(page,false,"Mumbai");
  const latest = page.locator(".turn").last();
  for(const [message,expected] of [
    ["i need sweet under 700", "another dish"],
    ["i am looking for paneer dish range of 500-1000", "between ₹500 and ₹1000"],
    ["i am allergy with onion and mirch", "onion and chilli (mirch)"],
    ["i am allergy with onion", "paused recommendations"],
    ["add the first one", "paused recommendations"],
    ["checkout", "paused recommendations"]
  ]){
    await page.getByLabel("Message Genie").fill(message);
    await click(page,"Send message");
    await expect(latest.locator("h2")).toContainText(expected);
    await expect(latest.locator("article")).toHaveCount(0);
  }
  await expect(page.getByText("Browse available dishes")).toHaveCount(0);
  await expect(page.locator(".compose .chip")).toHaveCount(0);
  expect((await basket(page)).items).toHaveLength(0);
});

test("dessert search retains the budget after an allergy answer",async({page})=>{
  await session(page,false);
  for(const text of ["looking for the sweet under 100 with no allergy","i dont have any allergy"]){
    await page.getByLabel("Message Genie").fill(text);
    await click(page,"Send message");
    const latest=page.getByRole("log").locator(".turn").last();
    await expect(latest.locator(".bubble")).toHaveText(text);
    await expect(latest.locator("h2")).toContainText("dessert under ₹100");
    await expect(latest.locator("article")).toHaveCount(0);
    await expect(latest).toContainText("search restaurants · ok");
  }
  expect((await basket(page)).items).toHaveLength(0);
});

test("Genie clarifies, remembers choices, checks out and cancels through MCP",async({page})=>{
  test.setTimeout(120000);
  await session(page,false);
  const log=page.getByRole("log");
  const latest=log.locator(".turn").last();
  async function say(text:string){
    await page.getByLabel("Message Genie").fill(text);
    await click(page,"Send message");
    await expect(latest.locator(".bubble")).toHaveText(text);
    await expect(page.locator("#tg")).toHaveAttribute("aria-busy","false",{timeout:30000});
  }
  const stream=page.waitForResponse(r=>r.url().endsWith("/api/chat"));
  await say("something nice");
  const body=await (await stream).text();
  expect(body).not.toMatch(/confirmation_id|challenge_id|api_key/i);
  if(process.env.VERIFY_GEMINI==="1"){
    expect(body).toContain("event: model_usage");
    expect(body).toMatch(/"provider":\s*"gemini"/);
  }
  await expect(latest).toContainText("Would you like something spicy or mild?");
  await say("spicy vegetarian under 500");
  await expect(latest.locator("article")).toHaveCount(2);
  await latest.locator("summary").click();
  await expect(latest).toContainText("search restaurants · ok");
  await expect(latest).toContainText("get menu · ok");
  await say("add it");
  await expect(latest).toContainText("Which one");
  expect((await basket(page)).items).toHaveLength(0);
  await say("second");
  expect((await basket(page)).items).toHaveLength(1);
  await say("checkout");
  await expect(latest).toContainText("Place this order?");
  await say("no");
  await say("yes");
  expect(await (await page.request.get("/api/orders")).json()).toHaveLength(0);
  await say("checkout");
  await click(page,"Yes");
  await expect(latest).toContainText("placed");
  await say("track order");
  await expect(latest).toContainText("Order #");
  await say("cancel order");
  await click(page,"Yes cancel order");
  await expect(latest).toContainText("cancelled");
  await click(page,"New chat");
  await say("yes");
  await expect(latest).toContainText("no active confirmation");
})
