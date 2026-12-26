// Execute the real shipped script; this remains a DOM smoke, not a browser claim.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync(process.argv[2],'utf8'),nodes={};
function element(){return {textContent:'',value:'',hidden:false,className:'',disabled:false,children:[],listeners:{},appendChild(c){this.children.push(c)},replaceChildren(){this.children=[]},addEventListener(n,f){this.listeners[n]=f}}}
const document={getElementById(id){return nodes[id]||(nodes[id]=element())},createElement(){return element()}};
document.getElementById('agentcheck-data').textContent=html.match(/id="agentcheck-data">([\s\S]*?)<\/script>/)[1];
const expected=JSON.parse(nodes['agentcheck-data'].textContent).snapshot;
const session=JSON.parse(nodes['agentcheck-data'].textContent).token;
vm.runInNewContext(html.match(/<script>\s*([\s\S]*?)<\/script>/)[1],{document,JSON,console,fetch(){throw Error('No network')}});
assert.equal(nodes['confirmed-event'].textContent,expected.presentation.confirmed_event.label);
assert.equal(nodes['proposed-event'].textContent,expected.presentation.proposed_event.label);
if(expected.result.diffs.some(d=>['event_id','account_id','calendar_id'].includes(d.field))){assert.equal(nodes['identity-difference'].hidden,false);assert(nodes['identity-difference'].textContent.includes('你确认的是'));}
if(expected.result.feedback_summary){assert.equal(nodes['primary-feedback'].hidden,false);assert.equal(nodes['primary-feedback'].textContent,expected.result.feedback_summary);}
else assert.equal(nodes['primary-feedback'].hidden,true);
assert.equal(nodes['keep-requirement'].textContent.startsWith('保留 '),true);
assert.equal(nodes['accept-proposal'].textContent.startsWith('改为 '),true);
assert.deepEqual(JSON.parse(nodes['raw-result'].textContent),expected.result);
assert.equal(nodes['source-label'].textContent,expected.operation_source?.label||'操作来源待核实');
assert.equal(nodes['recheck-button'].hidden,!session||expected.capabilities?.can_recheck_current!==true);
if(expected.capabilities?.can_keep_requirement!==true)assert.equal(nodes['keep-requirement'].hidden,true);
if(expected.capabilities?.can_accept_proposal!==true)assert.equal(nodes['accept-proposal'].hidden,true);
console.log(JSON.stringify({passed:true,status:expected.result.status,confirmed:nodes['confirmed-event'].textContent,proposed:nodes['proposed-event'].textContent,difference:nodes['identity-difference'].textContent,scope:'DOM smoke only'}));
