// Fulfil local files directly in a fresh, offline Playwright context.
// No server, signed-in profile or fallback to the network.
import { resolve, sep, extname } from "node:path";
import { realpath, stat } from "node:fs/promises";
import { fileURLToPath } from "node:url";

export const ROOT = fileURLToPath(new URL("../", import.meta.url));
export const SITE = "https://pad.localhost";
export const VIEWER = SITE + "/knowledge/index.html";
export async function offlineViewer(
  browser,
  viewport = { width: 1440, height: 990 },
) {
  const context = await browser.newContext({
    offline: true,
    serviceWorkers: "block",
    acceptDownloads: false,
    viewport,
    locale: "zh-CN",
  });
  const base = await realpath(ROOT);
  const errors = [];
  await context.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    const path = decodeURIComponent(url.pathname);
    if (
      url.origin === SITE &&
      (/^\/knowledge\/(index\.html|viewer\.css|data\.js|render\.js|viewer\.js)$/.test(
        path,
      ) ||
        /^\/pad\/images\/[0-9a-f]{40}\.(png|gif|jpg)$/.test(path))
    ) {
      try {
        const file = await realpath(resolve(base, path.slice(1)));
        if (file.startsWith(base + sep) && (await stat(file)).isFile())
          return await route.fulfill({ path: file });
      } catch (err) {
        errors.push(err.message);
      }
    }
    errors.push("unavailable asset " + path);
    return route.abort();
  });
  const page = await context.newPage();
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text().slice(0, 300));
  });
  return { context, page, errors };
}
