import { test, expect } from "@playwright/test";
import { session, basket } from "./live";

test.beforeEach(async ({page}) => {
  await page.addInitScript(() => {
    class Mic {
      lang = "";
      onresult!: (event: unknown) => void;
      onerror!: (event: unknown) => void;
      start() {
        if (this.lang !== "hi-IN") return this.onerror({error:"not-allowed"});
        document.body.dataset.mic = "on";
        window.addEventListener("speech", this.receive);
      }
      receive = (event: Event) => {
        const {text, final} = (event as CustomEvent).detail;
        this.onresult({results:[{0:{transcript:text},isFinal:final}]});
      };
      abort() {
        delete document.body.dataset.mic;
        window.removeEventListener("speech", this.receive);
      }
    }
    Object.defineProperty(window, "SpeechRecognition", {value:Mic});
    Object.defineProperty(window, "speechSynthesis", {value:{
      speak(audio: SpeechSynthesisUtterance) {
        document.body.dataset.voice = audio.lang + " " + audio.text;
        window.addEventListener("finish", () => {
          delete document.body.dataset.voice;
          audio.dispatchEvent(new Event("end"));
        }, {once:true});
      },
      cancel() { delete document.body.dataset.voice; }
    }});
  });
});

test("one tap starts a multi-turn voice conversation inside chat", async ({page}) => {
  await session(page,false);
  const say = (text:string,final=true) => page.evaluate(detail =>
    window.dispatchEvent(new CustomEvent("speech",{detail})), {text,final});
  const body = page.locator("body");
  await page.getByLabel("Message Genie").fill("saved draft");
  await page.getByLabel("Voice order").click();
  await expect(page.getByRole("log")).toBeVisible();
  await say("मुझे 100",false);
  await expect(page.getByLabel("Message Genie")).toHaveValue("मुझे 100");
  await expect(page.locator(".turn")).toHaveCount(0);
  await say("मुझे 100 रुपये से कम में मिठाई चाहिए");
  await expect(body).toHaveAttribute("data-voice",/hi-IN 100 रुपये/);
  await expect(body).not.toHaveAttribute("data-mic");
  await say("echo");
  await page.evaluate(() => window.dispatchEvent(new Event("finish")));
  await expect(body).toHaveAttribute("data-mic","on");
  await say("mujhe koi allergy nahi hai");
  await expect(body).toHaveAttribute("data-voice",/hi-IN 100 रुपये/);
  await expect(page.locator(".turn")).toHaveCount(2);
  await page.getByLabel("Stop voice chat").click();
  await expect(body).not.toHaveAttribute("data-voice");
  await expect(page.getByLabel("Message Genie")).toHaveValue("saved draft");
  await page.getByLabel("Voice order").click();
  await page.getByLabel("Voice language").selectOption("en-IN");
  await expect(page.getByText(/Microphone blocked/)).toBeVisible();
  expect((await basket(page)).items).toHaveLength(0);
});

test("Mumbai dessert budget and spicy follow-up from laptop speech", async ({page}) => {
  await session(page,false,"Mumbai");
  await page.getByLabel("Voice order").click();
  const body = page.locator("body");
  for (const [text, spoken] of [
    ["मुझे 300 के अंदर कोई मिठाई चाहिए थी और कैसे दिखा सकते हो", /hi-IN 300 रुपये से कम/],
    ["ट्री फॉर सोम 500", /hi-IN 500 रुपये तक भी मिठाई नहीं मिली/],
    ["स्पाइसी", /hi-IN .*रुपये/],
  ] as const) {
    await expect(body).toHaveAttribute("data-mic","on");
    await page.evaluate(text => window.dispatchEvent(new CustomEvent("speech",{detail:{text,final:true}})), text);
    await expect(body).toHaveAttribute("data-voice",spoken);
    await page.evaluate(() => window.dispatchEvent(new Event("finish")));
  }
  await expect(page.locator(".turn").last().locator("article").first()).toBeVisible();
  await page.getByLabel("Stop voice chat").click();
  expect((await basket(page)).items).toHaveLength(0);
});

test("voice checkout pauses for explicit in-chat approval", async ({page}) => {
  await session(page);
  await page.getByLabel("Voice order").click();
  await page.evaluate(() => window.dispatchEvent(new CustomEvent("speech",{detail:{text:"checkout karo",final:true}})));
  await expect(page.locator("body")).toHaveAttribute("data-voice",/Place this order/);
  await page.evaluate(() => window.dispatchEvent(new Event("finish")));
  await expect(page.getByLabel("Voice order")).toBeDisabled();
  await expect(page.locator("body")).not.toHaveAttribute("data-mic");
  await page.getByRole("button",{name:"No",exact:true}).click();
  await expect(page.getByRole("log")).toContainText("haven’t made any changes");
  expect(await (await page.request.get("/api/orders")).json()).toHaveLength(0);
});
