/* MOCK DOM evidence only. Not a browser rendering or actual model experiment. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2],'utf8');
class Element{constructor(){this.children=[];this.textContent='';this.hidden=false;this.disabled=false;this.checked=false;this.value='';this.attrs={};}replaceChildren(...x){this.children=x;}append(x){this.children.push(x);}setAttribute(k,v){this.attrs[k]=v;}}
const dom=new Map([...html.matchAll(/id="([\w-]+)"/g)].map(m=>[m[1],new Element()]));
const get=k=>{assert(dom.has(k),k);return dom.get(k);};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{document:{getElementById:get,createElement:()=>new Element()}},{timeout:2000});
assert.equal(get('status').textContent,'REVIEW');assert(get('got').textContent.includes('2042-07-09 14:25'));assert(get('want').textContent.includes('2042-07-09 15:25'));
assert(get('sourcebadge').textContent.includes('MOCK_ONLY'));assert(!get('sourcebadge').textContent.includes('人工策略'));assert(!get('evidence').textContent.includes('STALE_VALUE'));
const original=get('got').textContent;get('fix').onclick();assert.equal(get('status').textContent,'OK');assert.equal(get('got').textContent,get('want').textContent);assert(get('note').textContent.includes('没有实际提交'));
get('reset').onclick();assert.equal(get('got').textContent,original);get('hold').onclick();assert.equal(get('status').textContent,'PAUSED');assert.equal(get('got').textContent,original);
assert.equal(get('records').children.length,2);get('demo').checked=true;get('demo').onchange();assert.equal(get('records').children.length,3);
get('records').value='1';get('records').onchange();assert.equal(get('status').textContent,'OK');assert(get('want').textContent.includes('Person-X'));assert(!get('want').textContent.includes('John'));
console.log('MOCK DOM: dynamic dates/IDs, bound evidence, correction/pause/reset, correct model result, controls isolation and text rendering PASS');
