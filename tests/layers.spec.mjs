import { test, expect } from "@playwright/test";
import { readDocument } from "../core/current-layers.mjs";
test("visible roles only, no background title or ID on an unlabelled dialog", async ({
  page,
}) => {
  await page.setContent(`<main data-pad-source="59971:25405"><header><h1>任务</h1></header><nav><ul><li><a href="#task">任务</a></li></ul></nav>
 <div style="opacity:0"><button id="secret">不可见</button></div>
 <dialog id="plain"><h2 hidden>隐藏的标题</h2><p>确认</p><form method="dialog"><button>关闭</button></form></dialog>
 <section><h2>任务列表</h2><button id="open">详情</button></section></main>`);
  const before = await page.evaluate(readDocument);
  expect(before.title).toBe("任务");
  expect(before.sourceId).toBe("59971:25405");
  expect(before.data.filter((n) => n.role === "navitem")).toHaveLength(1);
  expect(before.data.filter((n) => n.role === "panel")).toHaveLength(1);
  expect(before.business.text).not.toContain("不可见");
  await page.locator("dialog").evaluate((d) => d.showModal());
  const after = await page.evaluate(readDocument);
  expect(after.dialog).toBe(true);
  expect(after.title).toBe("");
  expect(after.sourceId).toBeNull();
  expect(after.actions.map((a) => a.label)).toEqual(["关闭"]);
  expect(after.data.filter((n) => n.inside).map((n) => n.role)).toEqual([
    "dialog",
    "dialogbody",
    "dialogfooter",
    "dialogbutton",
  ]);
});
test("visible current state, dialog labelling and field requirements", async ({
  page,
}) => {
  await page.setContent(`<div class="app-layout"><nav><button id="a" aria-current="page">甲</button><button id="b">乙</button></nav><main>
 <input id="ro" value="常量" readonly><input type="search" id="query">
 <input type="file" id="file"><button disabled>无权限</button>
 <div role="dialog" id="d" aria-labelledby="label" hidden><strong id="label">未完成</strong><button>返回</button></div>
 </main></div>`);
  const read = () => page.evaluate(readDocument);
  const s = await read();
  expect(s.pending.map((n) => n.reason)).toEqual([
    "needs-input-case",
    "file-input-needs-local-adaptation",
  ]);
  expect(s.disabled.map((n) => n.selector)).toContain("#ro");
  await page.locator("#b").evaluate((e) => e.classList.add("active"));
  expect((await read()).business).not.toEqual(s.business);
  await page.locator("#d").evaluate((e) => (e.hidden = false));
  const active = await read();
  expect(active.title).toBe("未完成");
  expect(active.actions.map((n) => n.label)).toEqual(["返回"]);
  expect(active.pending).toHaveLength(0);
});
