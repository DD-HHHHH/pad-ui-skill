
import {h,defineComponent} from "vue";
import {describe} from "../shared/model.mjs";
function render(x,key=0){
 if(x===null||x===undefined||typeof x!=="object")return x;
 return h(x.tag,{...x.attrs,key},(x.children||[]).map((child,i)=>render(child,i)));
}
export const Pad=defineComponent({
 name:"Pad",
 props:{components:{type:Array,required:true},values:{type:Object,default:()=>({})}},
 emits:["change","action"],
 setup(p,{emit}){
  return ()=>h("div",{class:"pad-root"},p.components.map((c,i)=>
   render(describe(c,{values:p.values,onChange:(...a)=>emit("change",...a),onAction:(...a)=>emit("action",...a)}),i)
  ));
 }
});
