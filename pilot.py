from tasks import *
import urllib.request as http,time,difflib,traceback
OUT=BASE/'runs'/time.strftime('%Y%m%d-%H%M%S')
OUT.mkdir(parents=True)
def save(file,obj):
    (out/file).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def obj(**fields):
    return dict(type='object',properties=fields,required=list(fields),additionalProperties=False)
def arr(item,a,b):return dict(type='array',items=item,minItems=a,maxItems=b)
string=dict(type='string')
schema=obj(plans=arr(obj(steps=arr(obj(role=string,job=string),1,3)),2,2),pick=dict(type='integer',enum=[0,1]),why=string)
def llm(stage,prompt,limit):
    body=dict(model='qwen',messages=[dict(role='user',content=prompt)],temperature=0,seed=42,max_tokens=limit,response_format={'type':'json_object'},chat_template_kwargs={'enable_thinking':False})
    if stage=='planner': body['response_format']['schema']=schema
    req=http.Request('http://127.0.0.1:18437/v1/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+(BASE.parent/'qwen/.api-key').read_text().strip()})
    with http.build_opener(http.ProxyHandler({})).open(req,timeout=300) as r: ans=json.load(r)
    save(stage+'.json',ans)
    print(stage,ans['usage'],flush=True)
    usage.append(ans['usage'])
    return json.loads(ans['choices'][0]['message']['content'])
def plan(issue):
    p=llm('planner','''Multiple independent faults occur in different files. Plan for full public regression coverage and final verification against the public test source, beyond symptoms in issue. Design the most reliable team for this issue. Propose two distinct plans and pick the one most likely to pass all tests. Output only JSON {"plans":[{"steps":[{"role":"custom role","job":"specific responsibility"}]},{"steps":[...]}],"pick":0,"why":"brief"}. pick is 0 or 1. Each plan has 1 to 3 sequential agents. Each sees the latest source and edits directly; no tools, can read public test source but cannot execute tests before submission. Ensure all described symptoms are addressed. Total 9000 edit tokens split equally. Issue: '''+issue,850)
    assert len(p['plans'])==2 and p['pick'] in (0,1)
    steps=p['plans'][p['pick']]['steps']
    assert 1<=len(steps)<=3 and all(s['role'] and s['job'] for s in steps)
    save('frozen.json',steps)
    return steps
files=['__init__.py','_parse.py']
def solve(row):
    start=time.monotonic()
    issue=row['problem_statement']
    if '--alternate' in sys.argv:
        original=BASE/'runs'/('20261229-143526' if idx<3 else '20261229-143648')/row['instance_id']
        resp=json.loads((original/'planner.json').read_text())
        save('planner.json',resp)
        usage.append(resp['usage'])
        a=json.loads(resp['choices'][0]['message']['content'])
        steps=a['plans'][1-a['pick']]['steps']
        save('frozen.json',steps)
    else: steps=plan(issue)
    print('steps',steps,flush=True)
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root=Path(tmp)
        prepare(root,row)
        src=root/'src/iniconfig'
        orig={n:(src/n).read_text().splitlines() for n in files}
        current=orig.copy()
        for i,step in enumerate(steps):
            code=''.join('\n'+n+'\n'+ '\n'.join(f'{j}: {l}' for j,l in enumerate(current[n],1)) for n in files)
            a=llm('edit'+str(i),'''Fix the issue by editing these numbered Python files. Several independent bugs have been injected, including logic reversals, incorrect whitespace handling, swapped arguments and missing checks. Inspect BOTH files for ALL bugs including ones not mentioned. Preserve compatibility. Respond only JSON {"edits":[{"file":"_parse.py","start":10,"end":11,"lines":["    replacement code"]}]}. Replace inclusive 1-based ranges with a list of lines WITHOUT numbers, keep exact indentation. Use minimal nonoverlapping edits. Use [] for deletion. Allowed basenames __init__.py and _parse.py. Issue: '''+issue+'\nTeam: '+json.dumps(steps)+'\nYour step: '+json.dumps(step)+'\nPublic repository tests (read-only):\n'+(root/'testing/test_iniconfig.py').read_text()+'\nSource files:'+code+'\nThe entire public suite must pass. Check parser logic and accessor methods even if not described by issue.',9000//len(steps))
            edits=a['edits']
            assert all(e['file'] in files for e in edits)
            for n in files:
                lines=current[n].copy()
                prev=len(lines)+1
                for e in sorted([e for e in edits if e['file']==n],key=lambda e:-e['start']):
                    x,y=e['start'],e['end']
                    assert 1<=x<=y<prev and isinstance(e['lines'],list)
                    lines[x-1:y]=e['lines']
                    prev=x
                current[n]=lines
        diff=[]
        for n in files:
            f='src/iniconfig/'+n
            diff.extend(difflib.unified_diff(orig[n],current[n],'a/'+f,'b/'+f,lineterm=''))
        (out/'candidate.patch').write_text('\n'.join(diff)+'\n')
    with tempfile.TemporaryDirectory(dir=BASE) as tmp:
        root=Path(tmp)
        prepare(root,row)
        for n in files:(root/'src/iniconfig'/n).write_text('\n'.join(current[n])+'\n')
        fail=test(root,row)
    targets=set(row['FAIL_TO_PASS'])
    lost=set(row['PASS_TO_PASS'])&set(fail)
    fixed=len(targets-set(fail))
    result=dict(task=row['instance_id'],members=len(steps),fixed=fixed,targets=len(targets),regressions=len(lost),failed=fail,success=not fail,seconds=round(time.monotonic()-start,2),tokens=sum(t['completion_tokens'] for t in usage),input_tokens=sum(t['prompt_tokens'] for t in usage))
    result['reward']=round(int(not fail)+0.2*(0 if lost else fixed/len(targets))-0.10*min(1,(result['tokens']+result['input_tokens'])/50000)-0.05*min(1,result['seconds']/300),5)
    save('result.json',result)
    print(result,flush=True)
for idx,row in enumerate(rows()):
    if any(t.isdigit() for t in sys.argv[1:]) and str(idx) not in sys.argv[1:]:continue
    out=OUT/row['instance_id'];out.mkdir()
    usage=[]
    try:solve(row)
    except Exception as exc:
        traceback.print_exc()
        save('error.json',dict(error=str(exc)))
