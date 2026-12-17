import { existsSync } from "node:fs";
import { chromium } from "playwright";

export function executable() {
  if (process.env.PAD_BROWSER) {
    if (!existsSync(process.env.PAD_BROWSER))
      throw Error("PAD_BROWSER does not point to a browser");
    return process.env.PAD_BROWSER;
  }
  return [
    chromium.executablePath(),
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  ].find((path) => existsSync(path));
}
export const options = () => ({ executablePath: executable(), headless: true });
export const launch = () => chromium.launch(options());
if (process.argv[2] === "--check") {
  const browser = await launch();
  try {
    const page = await browser.newPage({ offline: true });
    await page.setContent('<main lang="zh">Pad</main>');
    if ((await page.locator("main").innerText()) !== "Pad")
      throw Error("offline page check failed");
    console.log(browser.version());
  } finally {
    await browser.close();
  }
}
