/* MOCK actual-style pause record regression, not a browser/model result. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2],'utf8');
class Element{constructor(){this.children=[];this.textContent='';this.hidden=false;this.disabled=false;this.checked=false;this.value='';this.attrs={};}replaceChildren(...x){this.children=x;}append(x){this.children.push(x);}setAttribute(k,v){this.attrs[k]=v;}}
const dom=new Map([...html.matchAll(/id="([\w-]+)"/g)].map(m=>[m[1],new Element()]));
const get=k=>{assert(dom.has(k),k);return dom.get(k);};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{document:{getElementById:get,createElement:()=>new Element()}},{timeout:2000});
assert.equal(get('status').textContent,'PAUSED');assert.equal(get('title').textContent,'已暂停，未提交');assert(!get('title').textContent.includes('一致'));assert(get('note').textContent.includes('不计为完成'));assert.equal(get('hold').disabled,true);
const original=get('got').textContent;get('fix').onclick();assert.equal(get('status').textContent,'OK');assert.equal(get('got').textContent,get('want').textContent);get('reset').onclick();assert.equal(get('status').textContent,'PAUSED');assert.equal(get('got').textContent,original);assert.equal(get('title').textContent,'已暂停，未提交');
console.log('MOCK paused model record: pause never shown as completion, correction local, reset restores pause PASS');
