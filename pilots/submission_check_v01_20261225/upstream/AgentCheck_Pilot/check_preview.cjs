/* Check the offline demo's state transitions with a minimal DOM. No network. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/AgentCheck_Preview.html','utf8');
class Element {
 constructor(){this.children=[];this.textContent='';this.hidden=false;this.attrs={}}
 replaceChildren(...children){this.children=children}
 append(node){this.children.push(node)}
 setAttribute(k,v){this.attrs[k]=v}
}
const items=new Map([...html.matchAll(/ id="(\w+)"/g)].map(m=>[m[1],new Element()]));
const get=k=>{assert(items.has(k));return items.get(k)};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{document:{getElementById:get,createElement:()=>new Element()}},{timeout:2000});
assert.equal(get('got').textContent,'09:00');
for(let i=0;i<3;i++){
 get('cases').children[i].onclick();
 assert.equal(get('rows').children.length,4);
 assert.equal(get('status').textContent,'建议先确认');
 assert.notEqual(get('got').textContent,get('want').textContent);
 get('fix').onclick();
 assert.equal(get('got').textContent,get('want').textContent);
 get('fix').onclick();
 get('hold').onclick();
 assert.equal(get('status').textContent,'已暂停');
 get('fix').onclick();
 get('policies').children[1].onclick();
 assert.equal(get('status').textContent,'与要求一致');
 assert.equal(get('got').textContent,get('want').textContent);
 get('policies').children[0].onclick();
}
console.log("All 3 cases, both policies, show differences, pause, correct and reset OK");
