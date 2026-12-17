
import React from "react";
import {describe} from "../shared/model.mjs";
function render(x,key=0){
 if(x===null||x===undefined||typeof x!=="object")return x;
 const {class:className,...attrs}=x.attrs||{};
 if((x.tag==="input"||x.tag==="textarea")&&attrs.onInput){attrs.onChange=attrs.onInput;delete attrs.onInput;}
 if(x.tag==="option")delete attrs.selected;
 return React.createElement(x.tag,{...attrs,className,key},...(x.children||[]).map((child,i)=>render(child,i)));
}
export function Pad({components,values={},onChange,onAction}){
 return React.createElement("div",{className:"pad-root"},...components.map((c,i)=>render(describe(c,{values,onChange,onAction}),i)));
}
