import json
from pathlib import Path
from cases import make
root=Path(__file__).parent
data={}
for actor in ('draft','preview'):
    data[actor]={}
    for line in (root/f'results/{actor}/decisions.jsonl').read_text(encoding='utf8').splitlines():
        row=json.loads(line)
        if row['seed']!=42:continue
        task=row['task'];arm=row['arm']
        assert row['mode']=='fixture' and row['actor']==actor
        target={'match':'keep','x':'x','y':'y'}.get(arm)
        data[actor].setdefault(task,{})[arm]=dict(request=row['request'],plan=row['plan'],utility=row['utility'],target=make(task).titles.get(target,'不展示'))
s=(root/'preview.template').read_text(encoding='utf8').replace('__DATA__',json.dumps(data,ensure_ascii=False).replace('<',r'\u003c'))
(root/'AgentCheck_Preview.html').write_text(s,encoding='utf8')
