
const allowed=new Set(["button","input","select","checkbox","radio","switch","tag","search","textarea","link","divider","progress","table","pagination","card","alert","tabs","list","empty","statistic","badge","skeleton","layout"]);
export const supported=[...allowed];
// Shared semantic DOM description; framework adapters must not restyle it.
const n=(tag,attrs={},children=[])=>({tag,attrs,children:Array.isArray(children)?children:[children]});
const change=(ctx,id)=>(e)=>ctx.onChange?.(id,e.target.type==="checkbox"?e.target.checked:e.target.value);
const click=(ctx,id,value)=>()=>ctx.onAction?.(id,value);
const opt=(o)=>typeof o==="object"?o:{value:String(o),label:String(o)};
export function describe(c,ctx={}){
 if(!c||typeof c.id!=="string"||!allowed.has(c.kind))throw Error("Unsupported component: "+c?.kind);
 const p=c.props||{},id=c.id,label=p.label??"", cls="pad-"+c.kind;
 const common={class:cls,"data-pad-id":id,"data-source":c.source||undefined};
 const value=ctx.values?.[id]??p.value??"";
 switch(c.kind){
 case "button":return n("button",{...common,"data-variant":p.variant||"primary",type:"button",disabled:!!p.disabled,onClick:click(ctx,id)},label);
 case "input":case "search":return n("input",{...common,type:c.kind==="search"?"search":"text","aria-label":label,placeholder:p.placeholder||"",value,disabled:!!p.disabled,onInput:change(ctx,id)});
 case "textarea":return n("textarea",{...common,"aria-label":label,placeholder:p.placeholder||"",value,onInput:change(ctx,id)});
 case "select":return n("select",{...common,"aria-label":label,value,disabled:!!p.disabled,onChange:change(ctx,id)},(p.options||[]).map(x=>{const o=opt(x);return n("option",{value:o.value},o.label)}));
 case "checkbox":case "switch":return n("label",common,[n("input",{type:"checkbox",role:c.kind==="switch"?"switch":undefined,checked:!!value,disabled:!!p.disabled,onChange:change(ctx,id)}),label]);
 case "radio":return n("fieldset",common,[n("legend",{},label),...(p.options||[]).map(x=>{const o=opt(x);return n("label",{},[n("input",{type:"radio",name:id,value:o.value,checked:value===o.value,onChange:change(ctx,id)}),o.label])})]);
 case "tag":case "badge":return n("span",{...common,"data-tone":p.tone||"primary"},label);
 case "link":return n("button",{...common,type:"button",onClick:click(ctx,id)},label);
 case "divider":return n("hr",common);
 case "progress":return n("progress",{...common,max:100,value:Number(value)||0,"aria-label":label});
 case "table":return n("table",common,[n("thead",{},n("tr",{},(p.columns||[]).map(k=>n("th",{scope:"col"},k.label||k.key)))),n("tbody",{},(p.rows||[]).map(r=>n("tr",{},(p.columns||[]).map(k=>n("td",{},String(r[k.key]??""))))))]);
 case "pagination":return n("nav",{...common,"aria-label":label||"Pagination"},Array.from({length:Math.min(100,Math.max(0,Number(p.pages)||0))},(_,i)=>n("button",{type:"button","aria-current":Number(value)===i+1?"page":undefined,onClick:click(ctx,id,i+1)},String(i+1))));
 case "tabs":return n("nav",{...common,"aria-label":label},(p.options||[]).map(x=>{const o=opt(x);return n("button",{type:"button","aria-current":value===o.value?"true":undefined,onClick:click(ctx,id,o.value)},o.label)}));
 case "list":return n("ul",common,(p.items||[]).map(x=>n("li",{},String(x))));
 case "empty":case "alert":case "statistic":return n("section",{...common,role:c.kind==="alert"?"status":undefined},[n("strong",{},label),n("div",{},String(p.text??value))]);
 case "skeleton":return n("div",{...common,"aria-busy":"true","aria-label":label||"Loading"});
 case "card":case "layout":return n("section",{...common,"data-layout":p.layout||undefined},[...(label?[n("h2",{},label)]:[]),...(c.children||[]).map(ch=>describe(ch,ctx))]);
 }
}
