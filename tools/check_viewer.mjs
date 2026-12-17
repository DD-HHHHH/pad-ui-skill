import assert from "node:assert/strict";
import { launch } from "./browser.mjs";
import { VIEWER, offlineViewer } from "./offline.mjs";
import { readFileSync } from "node:fs";
const catalog = JSON.parse(
  readFileSync(new URL("../knowledge/catalog.json", import.meta.url)),
);
const browser = await launch();
try {
  const { page, errors } = await offlineViewer(browser);
  await page.goto(VIEWER);
  await page.waitForSelector("#board svg rect", {
    state: "attached",
    timeout: 12000,
  });
  const actual = await page.evaluate(() => ({
    ...document.documentElement.dataset,
  }));
  assert.equal(actual.edition, catalog.edition);
  assert.equal(
    Number(actual.rows),
    Object.values(catalog.counts).reduce((a, b) => a + b),
  );
  assert.equal(
    await page.locator("#summary code").textContent(),
    "59971:25405",
  );
  assert.equal(
    await page
      .locator('#board [data-layer="I59971:25419;60144:17810"] path')
      .count(),
    3,
  );
  assert.ok(
    (
      await page
        .locator('#board [data-layer="I59971:25419;60144:17810"] path')
        .last()
        .getAttribute("fill")
    ).includes("246,83,83"),
  );
  assert.equal(await page.locator("#board svg[data-error]").count(), 0);
  for (const id of ["59971:36219", "141010:79536"]) {
    await page.locator("#type").selectOption("SECTION");
    await page.locator("#q").fill("配置");
    assert.equal(await page.locator('#list [data-id="' + id + '"]').count(), 1);
  }
  await page.locator("#q").fill("142724:47123");
  assert.equal(await page.locator("#list .row").count(), 0);
  await page.locator("#q").fill("144411:33053");
  await page.locator("#q").press("Enter");
  await page.locator("#detailTabs [data-pane=links]").click();
  await page
    .locator("#details .node")
    .filter({ hasText: "按钮组件" })
    .first()
    .click();
  assert.equal(
    await page.locator("#summary code").textContent(),
    "144411:33052",
  );
  await page.locator("#q").fill("I59971:25407;59971:16888");
  await page.locator("#list .row").click();
  assert.equal(
    await page.locator("#summary code").textContent(),
    "I59971:25407;59971:16888",
  );
  await page.evaluate(() => {
    location.hash = "59971:17970";
  });
  await page
    .locator('#board [data-layer="59971:18016"] path[data-contour=fill]')
    .first()
    .waitFor({ state: "attached" });
  assert.ok(
    (await page.locator("#board pattern[data-paint=angular] image").count()) >
      0,
  );
  const button = page.locator('#board [data-layer="59971:18074"]');
  const contour = await button
    .locator("path[data-contour=fill]")
    .first()
    .getAttribute("d");
  assert.match(
    contour,
    /C/,
    "per-vertex corner rounding must survive projection",
  );
  assert.equal(await button.locator("path[data-contour=stroke]").count(), 1);
  assert.match(
    await page
      .locator('#board [data-layer="I59971:18017;59971:17558"]')
      .evaluate((n) => n.style.filter),
    /blur.*drop-shadow/,
  );
  assert.deepEqual(errors, []);
  console.log(
    "Offline library, ordered IDs, mixed icon, duplicate titles and instance search OK",
  );
} finally {
  await browser.close();
}
