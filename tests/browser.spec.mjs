
import {test,expect} from "@playwright/test";
test("shared rendered layout, input interaction and pixel parity",async({page})=>{
 await page.goto("/");
 await page.evaluate(()=>document.fonts.ready);
 const react=page.locator("#react .pad-root"),vue=page.locator("#vue .pad-root");
 await expect(react.locator("[data-pad-id=name]")).toBeVisible();
 await expect(vue.locator("[data-pad-id=name]")).toBeVisible();
 for(const el of [react,vue]){
  await el.locator("[data-pad-id=name]").fill("New asset");
  await expect(el.locator("[data-pad-id=name]")).toHaveValue("New asset");
  await el.locator("[data-pad-id=active] input").check();
  await expect(el.locator("[data-pad-id=active] input")).toBeChecked();
  await el.locator("[data-pad-id=status]").selectOption("Pending");
  await expect(el.locator("[data-pad-id=status]")).toHaveValue("Pending");
  await el.locator("[data-pad-id=submit]").click();
  await expect(el.locator("tbody tr").first()).toContainText("New asset待执行是");
  await expect(el.locator("[data-pad-id=submit]")).toBeDisabled();
 }
 await page.locator("body").click({position:{x:1,y:1}});
 const r=await react.boundingBox(),v=await vue.boundingBox();
 expect(Math.abs(r.width-v.width)).toBeLessThanOrEqual(1);
 expect(Math.abs(r.height-v.height)).toBeLessThanOrEqual(1);
 const a=await react.screenshot({animations:"disabled",caret:"hide"}),b=await vue.screenshot({animations:"disabled",caret:"hide"});
 const fs=await import("node:fs/promises");await fs.mkdir(".private/browser-test",{recursive:true});await fs.writeFile(".private/browser-test/react.png",a);await fs.writeFile(".private/browser-test/vue.png",b);
 // A blurred shadow can round by one channel level at another GPU tile boundary.
 const {PNG}=await import("pngjs");
 const left=PNG.sync.read(a),right=PNG.sync.read(b);
 expect([left.width,left.height]).toEqual([right.width,right.height]);
 let max=0,changed=0;
 for(let i=0;i<left.data.length;i++){
  const delta=Math.abs(left.data[i]-right.data[i]);
  if(delta)changed++;
  max=Math.max(max,delta);
 }
 expect(max).toBeLessThanOrEqual(1);
 expect(changed/left.data.length).toBeLessThan(.001);
 // Browser parity is synthetic and does not certify source fidelity.
});
