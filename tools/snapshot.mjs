// Inspect one actual source layer in an offline browser at design size.
import { launch } from "./browser.mjs";
import { VIEWER, offlineViewer } from "./offline.mjs";
import { resolve, dirname } from "node:path";
import { writeFile, mkdir } from "node:fs/promises";
import { createHash } from "node:crypto";

const [id, output, width, height] = process.argv.slice(2);
if (
  !/^(?:I?\d+:\d+)(?:;\d+:\d+)*$/.test(id) ||
  !output?.endsWith(".png") ||
  !!width !== !!height
)
  throw Error(
    "Usage: node tools/snapshot.mjs NODE_ID new-image.png [width height]",
  );
const browser = await launch();
try {
  const { page, errors } = await offlineViewer(browser);
  await page.goto(VIEWER + "#" + encodeURIComponent(id));
  await page.waitForSelector("#summary code", { state: "attached" });
  if ((await page.locator("#summary code").textContent()) !== id)
    throw Error("Unknown or excluded layer");
  const svg = page.locator("#board > svg");
  if ((await svg.count()) !== 1)
    throw Error("Specify a layer, not a page or section");
  const meta = await svg.evaluate((s) => ({
    nodeId: s.querySelector(":scope > g[data-layer]")?.dataset.layer,
    revision: document.documentElement.dataset.edition,
    native: [s.viewBox.baseVal.width, s.viewBox.baseVal.height],
    status: document.querySelector("#status").textContent,
    masked: s.textContent.includes("已脱敏"),
    images: [
      ...new Set(
        Array.from(s.querySelectorAll("image"), (i) => i.href.baseVal).filter(
          (url) => !url.startsWith("data:"),
        ),
      ),
    ],
  }));
  if (meta.nodeId !== id) throw Error("Unexpected source identity");
  const dimensions = width
    ? [Number(width), Number(height)]
    : meta.native.map(Math.ceil);
  if (
    !dimensions.every((v) => Number.isInteger(v) && v >= 1 && v <= 16384) ||
    dimensions[0] * dimensions[1] > 50000000
  )
    throw Error("Invalid or excessive dimensions");
  if (
    width &&
    Math.abs(
      (dimensions[1] * meta.native[0]) / meta.native[1] - dimensions[0],
    ) > 1.5
  )
    throw Error("Provide a matching aspect ratio");
  await page.setViewportSize({ width: dimensions[0], height: dimensions[1] });
  await svg.evaluate(async (s, [w, h]) => {
    await Promise.all(
      [
        ...new Set(
          Array.from(s.querySelectorAll("image"), (i) => i.href.baseVal),
        ),
      ].map(async (href) => {
        const image = new Image();
        image.src = href;
        await image.decode();
      }),
    );
    for (const other of document.body.children) other.style.display = "none";
    document.body.append(s);
    document.body.style.cssText =
      "display:block;margin:0;padding:0;overflow:hidden;background:transparent";
    s.style.cssText =
      "display:block;position:fixed;inset:0;width:100vw;height:100vh;background:transparent";
    // The requested viewport may round both dimensions independently.
    s.setAttribute("preserveAspectRatio", "none");
    s.setAttribute("width", w);
    s.setAttribute("height", h);
    await document.fonts.ready;
    await new Promise((r) =>
      requestAnimationFrame(() => requestAnimationFrame(r)),
    );
  }, dimensions);
  if (errors.length || (await page.locator("svg[data-error]").count()))
    throw Error("Renderer errors " + errors.join(", "));
  const buffer = await page.screenshot({
    animations: "disabled",
    type: "png",
    omitBackground: true,
  });
  await mkdir(dirname(resolve(output)), { recursive: true });
  await writeFile(output, buffer, { flag: "wx" });
  console.log(
    JSON.stringify({
      ...meta,
      dimensions,
      browser: browser.version(),
      sha256: createHash("sha256").update(buffer).digest("hex"),
    }),
  );
} finally {
  await browser.close();
}
