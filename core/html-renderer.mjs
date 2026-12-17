import fs from "node:fs";
import { describe } from "../packages/shared/model.mjs";
import { compileRequest } from "./compile.mjs";
export function sharedStyle() {
  return fs
    .readFileSync(
      new URL("../packages/shared/style.css", import.meta.url),
      "utf8",
    )
    .replace(
      /^@import[^\n]+/m,
      fs.readFileSync(
        new URL("../pad/assets/pad-tokens.css", import.meta.url),
        "utf8",
      ),
    );
}
const escape = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
function element(n, owner, selected) {
  if (n == null) return "";
  if (typeof n !== "object") return escape(n);
  const { tag, attrs, children } = n;
  if (
    !/^(section|h2|button|input|textarea|select|option|label|fieldset|legend|span|hr|progress|table|thead|tbody|tr|th|td|nav|ul|li|strong|div)$/.test(
      tag,
    ) ||
    Object.keys(attrs).some(
      (k) =>
        !/^([a-z-]+|onClick|onInput|onChange)$/.test(k) ||
        (/^on/i.test(k) && typeof attrs[k] !== "function") ||
        ["style", "src", "href", "formaction"].includes(k),
    )
  )
    throw Error("unsafe descriptor");
  const id = attrs["data-pad-id"] || owner;
  const attributes = Object.entries(attrs).filter(
    ([k, v]) =>
      v != null &&
      v !== false &&
      typeof v !== "function" &&
      !(k === "value" && ["textarea", "select"].includes(tag)),
  );
  if (tag === "option" && String(attrs.value) === String(selected))
    attributes.push(["selected", true]);
  if (attrs.onClick) {
    let value;
    describeAction(n, (action) => (value = action));
    attributes.push(["data-action", JSON.stringify({ id, value })]);
  }
  const start =
    "<" +
    tag +
    attributes
      .map(([key, value]) => " " + key + '="' + escape(value) + '"')
      .join("") +
    ">";
  if (["input", "hr", "br", "img"].includes(tag)) return start;
  return (
    start +
    (tag === "textarea"
      ? escape(attrs.value ?? "")
      : children.map((c) => element(c, id, attrs.value)).join("")) +
    "</" +
    tag +
    ">"
  );
}
// Invoke only the local descriptor callback to capture the model's action payload.
let capture;
function describeAction(n, fn) {
  capture = fn;
  try {
    n.attrs.onClick();
  } finally {
    capture = undefined;
  }
}
export function compileHTML(request, catalog, approvals, mappings, sources) {
  const result = compileRequest(
    {
      ...request,
      outputs: request.outputs?.includes("html") ? request.outputs : ["html"],
    },
    catalog,
    approvals,
    mappings,
    sources,
  );
  if (!result.ready) return result;
  const body = result.outputs.web.components
    .map((c) => element(describe(c, { onAction: (_, v) => capture?.(v) })))
    .join("");
  const script =
    "document.addEventListener('click',e=>{const a=e.target.closest('[data-action]');if(a)document.dispatchEvent(new CustomEvent('pad-action',{detail:JSON.parse(a.dataset.action)}))});document.addEventListener('input',e=>{const a=e.target.closest('[data-pad-id]');if(a)document.dispatchEvent(new CustomEvent('pad-change',{detail:{id:a.dataset.padId,value:e.target.type==='checkbox'?e.target.checked:e.target.value}}))})";
  result.outputs.html =
    '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' +
    escape(request.name || "") +
    "</title><style>" +
    sharedStyle() +
    '</style><body class="pad-root">' +
    body +
    "<script>" +
    script +
    "</script></body></html>";
  return result;
}
