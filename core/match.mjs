
export const sourceKey=x=>JSON.stringify([x?.namespace,x?.nodeId]);
export const nonempty=x=>typeof x==="string"&&x.trim().length>0;
export const plain=x=>x!==null&&typeof x==="object"&&!Array.isArray(x)&&(Object.getPrototypeOf(x)===Object.prototype||Object.getPrototypeOf(x)===null);
const validSource=x=>plain(x)&&nonempty(x.namespace)&&nonempty(x.nodeId);
const safeSlot=k=>!["__proto__","constructor","prototype"].includes(k);
export function matchRequest(request,catalog,approvals=[]){
 if(!Array.isArray(request?.components)||!request.components.length)throw Error("components required");
 if(!Array.isArray(catalog)||!Array.isArray(approvals))throw Error("catalog and approvals must be arrays");
 if(catalog.some(c=>!validSource(c))||approvals.some(c=>!validSource(c)))throw Error("invalid source identity");
 const approved=new Set(approvals.map(sourceKey));
 const norm=x=>String(x??"").trim().toLowerCase();
 const blockers=[],components=[],ids=new Set();
 for(const item of request.components){
  if(!plain(item)||!nonempty(item.id)||ids.has(item.id)||item.id==="page"){
   blockers.push({reason:"invalid-or-duplicate-component-id",id:item?.id});continue;
  }
  ids.add(item.id);
  if(!nonempty(item.nodeId)&&!nonempty(item.name)){
   blockers.push({id:item.id,reason:"missing-component-selector"});continue;
  }
  if(item.nodeId&&!nonempty(item.namespace)){
   blockers.push({id:item.id,reason:"node-id-requires-namespace"});continue;
  }
  const slots=item.businessSlots??{};
  if(!plain(slots)||Object.keys(slots).some(k=>!safeSlot(k))){
   blockers.push({id:item.id,reason:"invalid-business-slots"});continue;
  }
  const candidates=catalog.filter(c=>(item.namespace?c.namespace===item.namespace:true)&&(item.nodeId?c.nodeId===item.nodeId:[c.name,...(Array.isArray(c.aliases)?c.aliases:[])].some(n=>nonempty(n)&&norm(n)===norm(item.name)))&&(!item.state||c.state===item.state)&&(!item.variant||c.variant===item.variant));
  const eligible=candidates.filter(c=>approved.has(sourceKey(c))&&nonempty(c.evidence));
  if(eligible.length!==1){blockers.push({id:item.id,reason:eligible.length?"ambiguous-approved-match":"no-approved-match",candidates:candidates.map(c=>({namespace:c.namespace,nodeId:c.nodeId}))});continue;}
  const c=eligible[0];
  if(Object.keys(slots).some(k=>!Array.isArray(c.slots)||!c.slots.includes(k))){blockers.push({id:item.id,reason:"unapproved-slot"});continue;}
  components.push({id:item.id,source:{namespace:c.namespace,nodeId:c.nodeId,approval:"approved",evidence:c.evidence},state:c.state||"default",businessSlots:slots});
 }
 return {components,blockers};
}
