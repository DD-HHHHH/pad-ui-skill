import React, {useState} from "react";
import {createRoot} from "react-dom/client";
import {createApp,h,ref} from "vue";
import {Pad as R} from "../packages/react/index.mjs";
import {Pad as V} from "../packages/vue/index.mjs";
import "../packages/shared/style.css";

const options=[{value:"Pending",label:"待执行"},{value:"Ready",label:"已就绪"}];
const init={status:"Ready",active:false,name:"",rows:[{name:"示例任务",status:"已就绪",active:"否"}]};
function components(v){
return [{id:"form",kind:"layout",props:{label:"任务配置"},children:[
 {id:"options",kind:"card",children:[
  {id:"name",kind:"input",props:{label:"任务名称",placeholder:"输入任务名称"}},
  {id:"status",kind:"select",props:{label:"任务状态",options}},
  {id:"active",kind:"checkbox",props:{label:"启用任务"}},
  {id:"submit",kind:"button",props:{label:"保存任务",disabled:!v.name.trim()}}
 ]},
 {id:"result",kind:"card",props:{label:"任务列表"},children:[
  {id:"table",kind:"table",props:{columns:[{key:"name",label:"任务名称"},{key:"status",label:"状态"},{key:"active",label:"启用"}],rows:v.rows}}
 ]}
]}]}
function save(v,id){
 if(id!=='submit'||!v.name.trim())return v;
 const row={name:v.name.trim(),status:options.find(o=>o.value===v.status).label,active:v.active?"是":"否"};
 return {...v,rows:[row,...v.rows],name:""};
}
function Demo(){
 const[v,set]=useState(init);
 return React.createElement(R,{components:components(v),values:v,onChange:(k,x)=>set(s=>({...s,[k]:x})),onAction:k=>set(s=>save(s,k))})
}
createRoot(document.getElementById("react")).render(React.createElement(Demo));
createApp({setup(){
 const values=ref({...init});
 return()=>h(V,{components:components(values.value),values:values.value,onChange:(k,x)=>values.value={...values.value,[k]:x},onAction:k=>values.value=save(values.value,k)})
}}).mount("#vue");
