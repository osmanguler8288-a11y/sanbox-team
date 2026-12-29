"""Constrained but task-specific team sampling. Only public requirements reach planner."""
from collection_data import *
import time,urllib.request as http
def api(model,prompt,schema,seed,limit,temp,timeout=420,port=None):
    port=18438 if model=='planner' else (port or 18437)
    fmt={'type':'json_object'}
    if schema:fmt['schema']=schema
    body=dict(model=model,seed=seed,temperature=temp,max_tokens=limit,messages=[dict(role='user',content=prompt)],response_format=fmt,chat_template_kwargs={'enable_thinking':False})
    req=http.Request(f'http://127.0.0.1:{port}/v1/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+(BASE.parent/'qwen/.api-key').read_text().strip()})
    started=time.time()
    with http.build_opener(http.ProxyHandler({})).open(req,timeout=timeout) as resp:answer=json.load(resp)
    return dict(raw=answer['choices'][0]['message']['content'],finish=answer['choices'][0]['finish_reason'],usage=answer['usage'],start=started,end=time.time(),seed=seed,model=model)
def obj(**properties):return dict(type='object',properties=properties,required=list(properties),additionalProperties=False)
def flows():
    return [(a,b,c) for a in ('one','split') for b in ('tests','review','both') for c in ('return','new')]
def sample(item):
    key,r=item
    d=ROOT/key
    if not read(d/'validated.json')['ok']:raise ValueError(key)
    if (d/'plans.json').exists():return
    plans=[]
    choices={'-'.join(t) for t in flows()}
    for i in range(6):
        schema=obj(flow=dict(type='string',enum=sorted(choices)),lead=dict(type='string'),partner=dict(type='string'),review=dict(type='string'),integrate=dict(type='string'))
        prompt="""You plan a Python bug fix before checkout. Pick the best remaining workflow for this issue. one=single initial developer; split=two simultaneous developers (lead handles primary API, partner handles supporting modules). tests=feedback from public tests, review=independent audit, both=both. return=lead revises, new=new integrator revises. Generate short task-specific role names AND duties for lead, partner, review and integrate; unused duties will be ignored. One line each, at most 18 words, no code. Make quality high within a total 4000 generated tokens. Fix all regressions. Available flows: """+str(sorted(choices))+'\nIssue: '+r['problem_statement']
        for trial in range(3):
            result=api('planner',prompt,schema,int(key)*100+i*5+trial,410,0.65)
            save(d/f'proposal-{i}-{trial}.json',result)
            try:
                plan=json.loads(result['raw'])
                if plan['flow'] in choices and all(plan[k].strip() for k in ['lead','partner','review','integrate']):break
            except (ValueError,KeyError,AttributeError):pass
        else:raise ValueError(key)
        choices.remove(plan['flow'])
        a,b,c=plan['flow'].split('-')
        if a=='one':plan.pop('partner')
        if b=='tests':plan.pop('review')
        plan['size']=1+int(a=='split')+int(b!='tests')+int(c=='new')
        plan['proposal']=i
        plan['seed']=result['seed']
        plans.append(plan)
    save(d/'plans.json',plans)
    print(key,[p['flow'] for p in plans],flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:list(pool.map(sample,rows().items()))
