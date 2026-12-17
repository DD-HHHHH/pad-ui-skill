
export function compareGeometry(reference,candidate,tolerance=1){
 if(!Number.isFinite(tolerance)||tolerance<0)throw Error("invalid tolerance");
 const actual=new Map();const failures=[];
 for(const item of candidate){if(actual.has(item.id))failures.push({id:item.id,reason:"duplicate"});actual.set(item.id,item);}
 for(const r of reference){const a=actual.get(r.id);if(!a){failures.push({id:r.id,reason:"missing"});continue}
 for(const k of ["x","y","width","height"]){if(!Number.isFinite(r[k])||!Number.isFinite(a[k])||Math.abs(r[k]-a[k])>tolerance)failures.push({id:r.id,property:k,expected:r[k],actual:a[k]});}}
 return {pass:failures.length===0,failures};
}
