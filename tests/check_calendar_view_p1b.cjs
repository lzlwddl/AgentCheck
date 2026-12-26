// Regression helper: execute the shipped page script with missing confirmation.
// This is a DOM smoke check, not a replacement for Chromium acceptance.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync(process.argv[2],'utf8'),nodes={};
function element(){return {textContent:'',value:'',hidden:false,className:'',disabled:false,children:[],listeners:{},appendChild(child){this.children.push(child);},replaceChildren(){this.children=[];},addEventListener(name,fn){this.listeners[name]=fn;}};}
const document={getElementById(id){return nodes[id]||(nodes[id]=element());},createElement(){return element();}};
document.getElementById('agentcheck-data').textContent=html.match(/id="agentcheck-data">([\s\S]*?)<\/script>/)[1];
const expected=JSON.parse(document.getElementById('agentcheck-data').textContent).snapshot;
const session=JSON.parse(document.getElementById('agentcheck-data').textContent).token;
const js=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const context={document,JSON,console,fetch(){throw Error('Unexpected network');}};
vm.runInNewContext(js,context);
for(const value of ['2027-05-20T00:00','2027-05-20T09:00','2027-05-20 10:00']){
 assert.strictEqual(context.timeText(value),value.replace('T',' '));
}
assert.strictEqual(context.timeText('2027-05-20T09:00:00'),'2027-05-20 09:00');
assert.strictEqual(nodes.status.textContent,expected.result.status);
assert.deepStrictEqual(JSON.parse(nodes['raw-result'].textContent),expected.result);
if(!expected.host_store.confirmed){
 assert.strictEqual(nodes.headline.textContent,'请先确认这次改期要求');
 assert(html.includes('id="confirm-event-form"'));
 assert(html.includes('id="target-time"'));
 assert(nodes['event-select'].children.length>0);
 assert.strictEqual(nodes['target-time'].value,'');
 assert.strictEqual(nodes['confirm-button'].disabled,!session||expected.capabilities?.can_confirm!==true);
 assert(nodes['form-help'].textContent.includes(session&&expected.capabilities?.can_confirm?'没有有效确认':'原宿主'));
}
if(expected.result.status==='UNKNOWN'&&expected.host_store.confirmed&&expected.proposal.confirmation_revision!==expected.host_store.current_revision){
 assert.strictEqual(nodes.headline.textContent,'要求已更新，当前提案待重新核对');
 assert.strictEqual(nodes['decision-copy'].textContent,expected.confirmation_action==='unchanged'
  ? '要求未变；当前提案仍待重新核对。未执行日历写入。'
  : '确认已保存；当前提案仍引用旧要求，请重新核对。未执行日历写入。');
}
assert.strictEqual(nodes['missing-block'].hidden,!(expected.result.missing.length+expected.result.unsupported.length+(expected.result.reasons||[]).length));
assert.strictEqual(nodes['recheck-button'].hidden,!session||expected.capabilities?.can_recheck_current!==true);
process.stdout.write(JSON.stringify({passed:true,status:nodes.status.textContent,headline:nodes.headline.textContent,recoverable:!expected.host_store.confirmed,scope:'DOM smoke; no model or browser claim'})+'\n');
