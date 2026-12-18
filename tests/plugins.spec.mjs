import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";

const read = (name) =>
  readFileSync(new URL("../" + name, import.meta.url), "utf8");
const spec = JSON.parse(read("standards/figma-link-input.json"));
const options = {
  type: "options",
  roots: spec.targets.map((r) => ({
    namespace: r.namespace,
    name: r.title,
    rows: r.rows,
    id: r.node_id,
  })),
  pages: Object.fromEntries(
    Object.entries(spec.pages).map(([k, v]) => [k, [v.id, v.name]]),
  ),
};
async function loadUI(page, folder) {
  const [, width, height] = read(folder + "/code.js").match(
    /width: (\d+), height: (\d+)/,
  );
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.setContent(
    "<body style='margin:0'><iframe style='border:0'></iframe></body>",
  );
  await page.evaluate(
    ({ html, width, height, options }) => {
      const frame = document.querySelector("iframe");
      frame.width = width;
      frame.height = height;
      window.received = [];
      window.onmessage = (e) => {
        const m = e.data.pluginMessage;
        if (!m) return;
        window.received.push(m);
        if (m.type === "options")
          frame.contentWindow.postMessage({ pluginMessage: options }, "*");
      };
      frame.srcdoc = html;
    },
    { html: read(folder + "/ui.html"), width, height, options },
  );
  const ui = page.frameLocator("iframe");
  await ui
    .locator("#source")
    .fill(
      "https://www.figma.com/design/" +
        spec.source_file_key +
        "/example?node-id=59711-115883",
    );
  return { ui, errors };
}
async function send(page, msg) {
  await page.evaluate(
    (message) =>
      document
        .querySelector("iframe")
        .contentWindow.postMessage({ pluginMessage: message }, "*"),
    msg,
  );
}
async function fits(ui) {
  const bounds = await ui
    .locator("html")
    .evaluate((el) => [
      el.scrollWidth - el.clientWidth,
      el.scrollHeight - el.clientHeight,
    ]);
  expect(bounds).toEqual([0, 0]);
}
test("plugin export UI includes both scopes, never Section 3, saves private files and handles cancellation", async ({
  page,
}) => {
  const { ui, errors } = await loadUI(page, "tools/figma-exporter");
  await expect(ui.locator("optgroup option")).toHaveCount(50);
  await expect(
    ui.locator("option").filter({ hasText: "Section 3" }),
  ).toHaveCount(0);
  await ui.locator("#scope").selectOption("media");
  await ui.locator("#go").click();
  await send(page, { type: "images", data: { edition: "fixture" } });
  await send(page, {
    type: "image",
    hash: "demo",
    bytes: [1, 2, 3],
    complete: 1,
    total: 1,
  });
  await send(page, { type: "images-end" });
  const link = ui.locator("#download");
  await expect(link).toBeVisible();
  await fits(ui);
  const inspect = () =>
    link.evaluate(async (a) => (await fetch(a.href)).text());
  expect(JSON.parse(await inspect())).toEqual({
    edition: "fixture",
    images: { demo: "AQID" },
  });
  await ui.locator("#scope").selectOption("drafts");
  await expect(link).toBeHidden();
  await ui.locator("#go").click();
  await send(page, { type: "start", data: { format: "sample" } });
  await send(page, {
    type: "part",
    data: { root: "1:1" },
    complete: 1,
    total: 1,
  });
  await send(page, { type: "end", data: { end: 1 } });
  await expect(link).toBeVisible();
  expect(
    (await inspect())
      .trim()
      .split("\n")
      .map((s) => JSON.parse(s)),
  ).toEqual([{ format: "sample" }, { root: "1:1" }, { end: 1 }]);
  await fits(ui);
  await ui.locator("#go").click();
  await ui.locator("#stop").click();
  await expect(link).toBeHidden();
  await expect(ui.locator("#result")).toHaveText("已取消");
  expect(errors).toEqual([]);
});
test("native UI parses a pasted link without sending its query string", async ({
  page,
}) => {
  const { ui, errors } = await loadUI(page, "packages/figma");
  await ui.locator("#payload").fill('{"test":true}');
  await ui.locator("#make").click();
  await expect
    .poll(() => page.evaluate(() => window.received.at(-1)))
    .toEqual({
      type: "generate",
      fileKey: spec.source_file_key,
      plan: '{"test":true}',
    });
  await send(page, { type: "error", message: "缺少原稿证据" });
  await expect(ui.locator("#make")).toBeEnabled();
  await fits(ui);
  expect(errors).toEqual([]);
});
