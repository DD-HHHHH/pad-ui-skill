// Render the same scoped projection as the offline inspector. No service
// credentials, external assets, fonts or user-provided HTML are used.
import { readFileSync } from "node:fs";
import { launch } from "./browser.mjs";
import { offlineViewer, VIEWER } from "./offline.mjs";
const keys = JSON.parse(readFileSync(0, "utf8"));
const browser = await launch();
try {
  const { page, errors } = await offlineViewer(browser);
  await page.goto(VIEWER);
  await page.waitForSelector("html[data-rows]", {
    state: "attached",
    timeout: 20000,
  });
  const data = await page.evaluate(async (ids) => {
    const results = {};
    for (const id of ids) {
      location.hash = encodeURIComponent(id);
      for (let tries = 0; tries < 120; tries++) {
        if (document.querySelector("#summary code")?.textContent === id) break;
        await new Promise((r) => requestAnimationFrame(r));
      }
      const live = document.querySelector("#board > svg");
      if (live?.querySelector(":scope > g[data-layer]")?.dataset.layer !== id)
        throw Error("missing scoped layer " + id);
      const svg = live.cloneNode(true);
      const { width, height } = svg.viewBox.baseVal;
      svg.setAttribute("width", width);
      svg.setAttribute("height", height);
      svg.removeAttribute("style");
      if (svg.querySelector("foreignObject,text,image")) {
        results[id] = {
          reason: svg.querySelector("image")
            ? "media"
            : svg.textContent.trim()
              ? "text"
              : "background-blur",
        };
        continue;
      }
      if (
        svg.querySelector(
          "script,style,iframe,a,animate,animateMotion,animateTransform,set",
        )
      )
        throw Error("unsupported SVG element " + id);
      // Local IDs must be stable even if the viewer drew other cards first.
      const names = new Map();
      for (const node of svg.querySelectorAll("[id]")) {
        const alias = "icon-" + (names.size + 1);
        names.set(node.id, alias);
        node.id = alias;
      }
      for (const node of svg.querySelectorAll("*")) {
        for (const attr of [...node.attributes]) {
          if (/^on/i.test(attr.name) || /href/i.test(attr.name))
            throw Error("unexpected external SVG attribute");
          if (attr.value.includes("url("))
            node.setAttribute(
              attr.name,
              attr.value.replace(/url\(#([^)]+)\)/g, (_, key) => {
                if (!names.has(key)) throw Error("missing local target " + key);
                return "url(#" + names.get(key) + ")";
              }),
            );
        }
      }
      const raw = new XMLSerializer().serializeToString(svg);
      const img = new Image();
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(raw);
      await img.decode();
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.ceil(width * 2));
      canvas.height = Math.max(1, Math.ceil(height * 2));
      const ctx = canvas.getContext("2d");
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
      if (!pixels.some((value, k) => k % 4 === 3 && value > 0)) {
        results[id] = { reason: "empty-visible-paint" };
        continue;
      }
      results[id] = {
        svg: raw,
        width,
        height,
        layers: [...svg.querySelectorAll("g[data-layer]")].map(
          (g) => g.dataset.layer,
        ),
      };
    }
    return results;
  }, keys);
  if (errors.length) throw Error(errors.join(", "));
  process.stdout.write(JSON.stringify(data));
} finally {
  await browser.close();
}
