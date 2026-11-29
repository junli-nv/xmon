const fs=require("fs"),vm=require("vm"),assert=require("assert");
const supplied=fs.readFileSync(process.argv[2],"utf8");
const payload=supplied.match(/const recording=(.+);\r?\n/);
assert(payload,"recording payload missing");
JSON.parse(payload[1]);
const template=fs.readFileSync(require("path").join(__dirname,"../src/xmon/report.html"),"utf8");
const html=template.replace("/*XMON_DATA*/null",payload[1]);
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

for(const value of [1e21, 1e-9, 1024, 0, -1e-12]){
 const text=vm.runInContext(`formatNumber(${value})`,context);
 assert(!/[eE][+-]?\d/.test(text),`scientific notation: ${text}`);
}
assert.strictEqual(vm.runInContext("formatNumber(1e-9)",context),"0.000000001");
assert.strictEqual(vm.runInContext("formatNumber(1024)",context),"1,024");
assert.strictEqual(vm.runInContext("formatNumber(null)",context),"N/A");
console.log("Decimal formatting: large, small, negative, zero, and missing values passed");
