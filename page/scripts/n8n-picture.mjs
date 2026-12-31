// Takes a picture of a workflow in n8n's own editor. It needs a fresh n8n, because it makes up the owner and the password itself.
//
//   node page/scripts/n8n-picture.mjs http://127.0.0.1:5678 wake-somebody artifacts/n8n.png
import { randomBytes } from "node:crypto";
import { chromium } from "playwright-core";

const [address, workflow, picture] = process.argv.slice(2);
const MARGIN = 26;
const browser = await chromium.launch({ channel: process.platform === "win32" ? "msedge" : "chrome" });
const page = await browser.newPage({ viewport: { width: 1700, height: 860 }, deviceScaleFactor: 2 });
const owner = { email: "owner@kelp-lane.example", firstName: "Kelp", lastName: "Lane", password: `Aa1${randomBytes(12).toString("hex")}` };
const answer = await page.request.post(`${address}/rest/owner/setup`, { data: owner });
if (!answer.ok()) throw new Error(`n8n doesn't let me in: ${answer.status()} ${await answer.text()}`);
await page.goto(`${address}/workflow/${workflow}`);
const steps = page.locator(".vue-flow__node");
await steps.first().waitFor({ timeout: 60000 });
await page.waitForTimeout(2500);
await page.keyboard.press("1"); // everything on the screen
// Only the workflow: no tips, no buttons, no menus.
await page.addStyleTag({ content: "[data-reka-popper-content-wrapper], [role=dialog], .vue-flow__panel, .vue-flow__controls { display: none !important }" });
await page.waitForFunction(() => [...document.querySelectorAll(".vue-flow__node img")].every((icon) => icon.complete && icon.naturalWidth));
await page.waitForLoadState("networkidle");
await page.waitForTimeout(1500);
const boxes = (await Promise.all((await steps.all()).map((step) => step.boundingBox()))).filter(Boolean);
const [left, top] = [Math.min(...boxes.map((box) => box.x)) - 60, Math.min(...boxes.map((box) => box.y)) - MARGIN];
const right = Math.max(...boxes.map((box) => box.x + box.width)) + 60;
const bottom = Math.max(...boxes.map((box) => box.y + box.height)) + 50;
await page.screenshot({ path: picture, clip: { x: left, y: top, width: right - left, height: bottom - top } });
console.log(`${boxes.length} steps of “${workflow}” are on the picture.`);
await browser.close();
