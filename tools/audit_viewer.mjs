/** Offline rendering smoke test of every artboard, set and component. */
import { gunzipSync } from "node:zlib";
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { launch } from "./browser.mjs";
import { ROOT, VIEWER, offlineViewer } from "./offline.mjs";
const root = join(ROOT, ".private/viewer-audit");
mkdirSync(root, { recursive: true });
const all = JSON.parse(
  gunzipSync(readFileSync(join(ROOT, "knowledge/entries.json.gz"))),
);
const rows = all.filter((x) =>
  ["FRAME", "COMPONENT", "COMPONENT_SET"].includes(x.kind),
);
const browser = await launch();
const checked = [],
  failed = [];
try {
  const { page, errors } = await offlineViewer(browser);
  await page.goto(VIEWER);
  await page.waitForSelector("html[data-rows]", {
    state: "attached",
    timeout: 15000,
  });
  const revision = await page.evaluate(
    () => document.documentElement.dataset.edition,
  );
  // Walk the same hash route as a user following a link to the source.
  for (const n of rows) {
    const previous = errors.length;
    try {
      const r = await page.evaluate(
        async ({ id, name }) => {
          location.hash = id;
          for (let i = 0; i < 100; i++) {
            if (document.querySelector("#summary code")?.textContent === id)
              break;
            await new Promise((r) => requestAnimationFrame(r));
          }
          const svg = document.querySelector("#board > svg"),
            root = svg?.querySelector(":scope > g");
          if (
            !svg ||
            root?.getAttribute("data-layer") !== id ||
            svg.getAttribute("aria-label") !== name
          )
            throw Error("wrong target");
          const dim = svg.getBoundingClientRect();
          if (!dim.width || !dim.height) throw Error("empty preview viewport");
          const urls = [
            ...new Set(
              Array.from(svg.querySelectorAll("image"), (i) =>
                i.getAttribute("href"),
              ),
            ),
          ];
          await Promise.all(
            urls.map(async (url) => {
              const img = new Image();
              img.src = url;
              await img.decode();
              if (!img.naturalWidth || !img.naturalHeight)
                throw Error("image has no dimensions");
            }),
          );
          const invalid = svg.querySelector(
            "[transform*='NaN'],[d*='NaN'],[width='NaN'],[height='NaN']",
          );
          if (svg.dataset.error || invalid)
            throw Error("asset or geometry error");
          return {
            id,
            layers: svg.querySelectorAll("g[data-layer]").length,
            images: urls.length,
            width: dim.width,
            height: dim.height,
          };
        },
        { id: n.id, name: n.title },
      );
      checked.push(r);
      if (errors.length > previous)
        failed.push({ id: n.id, errors: errors.slice(previous, previous + 3) });
    } catch (error) {
      failed.push({ id: n.id, error: error.message.slice(0, 240) });
    }
    if ((checked.length + failed.length) % 100 === 0)
      console.log("checked", checked.length, "errors", failed.length);
  }
  const result = {
    revision,
    expected: rows.length,
    checked: checked.length,
    failed,
    errors: errors.slice(0, 50),
    browser: browser.version(),
    kindCounts: Object.fromEntries(
      ["FRAME", "COMPONENT_SET", "COMPONENT"].map((k) => [
        k,
        rows.filter((n) => n.kind === k).length,
      ]),
    ),
    pass: rows.length === checked.length && !errors.length && !failed.length,
  };
  writeFileSync(
    join(root, "report.json"),
    JSON.stringify({ ...result, records: checked }, null, 2),
  );
  console.log(JSON.stringify(result).slice(0, 1300));
  if (!result.pass) process.exitCode = 1;
} finally {
  await browser.close();
}
