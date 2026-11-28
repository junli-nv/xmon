const fs=require("fs"),vm=require("vm"),assert=require("assert");
const html=fs.readFileSync(process.argv[2],"utf8");
const match=html.match(/<script>([\s\S]*)<\/script>/);
assert(match,"embedded script missing");
let draws=0;
class Element{
 constructor(){this.children=[];this.value="";this.style={};this.clientWidth=1100;}
 append(item){if(!this.children.length)this.value=item.value||"";this.children.push(item);}
 add(item){this.append(item);}
 replaceChildren(...items){this.children=[];this.value="";for(const item of items)this.append(item);}
 getContext(){return new Proxy({}, {get:(_,key)=>()=>{if(key==="lineTo")draws++;},set:()=>true});}
}
const nodes=new Map(),doc={
 getElementById:id=>{if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);},
 createElement:()=>new Element()
};
const context=vm.createContext({
 document:doc,window:{devicePixelRatio:1,addEventListener(){}},
 Option:function(label,value){this.textContent=label;this.value=value;},console
});
vm.runInContext(match[1],context,{timeout:10000});
assert(doc.getElementById("metric").children.length>0);
assert(doc.getElementById("meta").textContent.includes("samples"));
const total=vm.runInContext("points.length",context);
assert(total>0);
doc.getElementById("start").value="2099-01-01T00:00";
doc.getElementById("start").onchange();
assert.strictEqual(vm.runInContext("points.length",context),0);
doc.getElementById("reset").onclick();
assert.strictEqual(vm.runInContext("points.length",context),total);
for(const option of doc.getElementById("metric").children){
 doc.getElementById("metric").value=option.value;
 doc.getElementById("metric").onchange();
 doc.getElementById("plot").onmousemove({offsetX:300});
}
assert(draws>0);
assert(!/<script[^>]+src=/.test(html),"external JavaScript dependency");
console.log("HTML runtime: initialized, metrics, ranges, hover, reset and line drawing passed");
