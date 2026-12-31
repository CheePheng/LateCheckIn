// Visits the page like somebody who is curious, and complains about everything that doesn't work.
//
//   node scripts/visit.mjs http://127.0.0.1:4174/ [folder for pictures]
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const [address, pictures] = process.argv.slice(2);
const browser = await chromium.launch({ channel: process.platform === "win32" ? "msedge" : "chrome" });
const problems = [];
// The page tells about the last night on GitHub. Before it goes online, there hasn't been any.
const online = !address.includes("127.0.0.1");
const noNightYet = (line) => !online && line.location().url.endsWith("/night.json");
if (pictures) mkdirSync(pictures, { recursive: true });

async function visit(width, height) {
  const page = await browser.newPage({ viewport: { width, height } });
  const complain = (what) => problems.push(`${width} px: ${what}`);
  page.on("pageerror", (error) => complain(`error: ${error}`));
  page.on("console", (line) => ["error", "warning"].includes(line.type()) && !noNightYet(line) && complain(`console: ${line.text()}`));
  page.on("requestfailed", (request) => complain(`not loaded: ${request.url()}`));
  const picture = (name) => pictures && page.screenshot({ path: `${pictures}/${name}-${width}.png`, fullPage: true });
  const press = (name) => page.getByRole("button", { name, exact: true }).click();
  const phone = page.locator(".phone .thread");
  const expect = async (what, where, text, seconds = 40) => {
    try {
      await where.filter({ hasText: text }).first().waitFor({ timeout: seconds * 1000 });
    } catch {
      complain(`${what}: “${text}” never came`);
    }
  };
  const fits = async (where) => {
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
    if (content > screen) complain(`${where} is ${content - screen} px too wide`);
  };

  const theComputerDies = async () => {
    await press("the computer dies in the middle?");
    await page.getByRole("button", { name: "Let another one take over" }).click({ timeout: 40000 });
    await page.getByRole("button", { name: "Once more" }).waitFor({ timeout: 40000 });
    const answers = await page.locator(".phone .bubble.desk:not(.typing)").count();
    if (answers !== 1) complain(`After the computer died, there are ${answers} answers.`);
  };

  await page.goto(address, { waitUntil: "load" });
  await fits("The night");
  await picture("night-before");
  await press("Let the desk answer");
  await expect("The empty battery", phone, "7264");
  await expect("The empty battery", page.locator(".note"), "battery");
  await page.getByRole("button", { name: "Once more" }).waitFor();
  await picture("night-after");

  await press("What if the key box is empty, too?");
  await expect("The empty key box", page.locator(".farah"), "What do you say?");
  await page.locator(".answers button").first().click();
  await expect("The empty key box", phone, /\b(ten|10)\b/i);

  await theComputerDies();

  await page.getByRole("link", { name: "Test results" }).click();
  await page.locator(".houses").waitFor();
  const windows = await page.locator(".houses button").count();
  if (windows !== 240) complain(`${windows} windows instead of 240`);
  await page.locator(".houses .plain button:not(.lit)").nth(3).click();
  await expect("A dark window", page.locator(".conversation"), "wrong");
  await fits("Test results");
  await picture("results");
  if (width > 860) {
    // Here the real desk has to come: Python, its libraries and all of the desk's code.
    const again = page.getByRole("button", { name: "Sit the exam again" });
    await again.waitFor({ timeout: 90000 }).catch(() => complain("The real desk never opened."));
    if (await again.isVisible()) {
      await again.click();
      await expect("The exam in the browser", page.locator(".again"), "The same as on that night.", 180);
      await picture("results-again");
      await page.getByRole("link", { name: "The night" }).click();
      await press("it smells of gas?");
      await expect("The real desk", page.locator(".source"), "This is the real desk.");
      await expect("The smell of gas", phone, "999");
      await theComputerDies();
      await expect("The real desk after the power cut", page.locator(".source"), "This is the real desk.");
    }
  }

  await page.getByRole("link", { name: "How it works" }).click();
  await page.getByText("For engineers").click();
  if (online) await expect("The last night", page.locator(".engineers"), "guests got exactly the one right answer");
  await fits("How it works");
  await picture("how");
  await page.close();
}

await Promise.all([visit(1440, 900), visit(390, 844)]);
await browser.close();
if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}
console.log("The page works, on a big screen and on a phone.");
