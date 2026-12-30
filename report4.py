"""No extrapolation from partial tasks or synthetic traces."""
from pathlib import Path
import json,statistics as st,random
def read(f):return json.loads(f.read_text())
def report(root):
    m=read(root/'manifest.json')
    out=['# B4.1 verified pairs','']
    for group in ('target','random'):
        specs=[x for x in m['tasks'] if x['group']==group and (root/str(x['index'])/'verified.json').exists()]
        if not specs:continue
        rows=[];plans=[]
        for spec in specs:
            d=root/str(spec['index'])
            z=read(d/'verified.json')
            assert len(z)==15 and {(r['arm'],r['seed']) for r in z}=={(k,s) for k in m['config']['arms'] for s in m['config']['seeds']}
            rows.extend(z);plans.append(read(d/'allocation.json'))
        def metrics(r):
            f,s,g=r['components'][:3]
            return dict(F=f,S=s,R=r['reward'],G=g,util=r['generated']/4000,truncated=int(r['truncated']>0),
                terminal_truncation=int(r['terminal_truncation']),rejected=int(r['rejected']>0),input=r['prompt'],output=r['generated'],returned=r['budget']['recycled'],
                reused=r['budget']['reused'],seconds=r['seconds'],F10=f*10000/(r['prompt']+r['generated']))
        z={k:[metrics(r) for r in rows if r['arm']==k] for k in m['config']['arms']}
        out.extend([f"## {group} · {len(specs)} tasks · {len(rows)} runs · {sum(x['stage']=='extra' for x in specs)} single-file",'',
            '|metric|solo|A|B|C|D|','|---|---|---|---|---|---|'])
        for k in z['A'][0]:
            out.append('|'+k+'|'+''.join(f'{st.mean(v[k] for v in vals):.5f}|' for vals in z.values()))
        def ratio(a):
            den=sum(r['returned'] for r in a)
            return f"{sum(r['reused'] for r in a)/den:.5f}" if den else 'NA'
        out.append('|reuse_fraction|'+'|'.join(ratio(v) for v in z.values())+'|')
        out.extend(['','Planner totals '+str({k:sum(p['cost'][k] for p in plans) for k in ('input','output','seconds')})+
            ' · fallback '+str(sum(p['fallback'] for p in plans))+' · invalid '+str(sum(len(p['errors']) for p in plans))+
            ' · resumed '+str(sum(r['resumed'] for r in rows)),'','|contrast|F|R|S|truncated|terminal_truncation|rejected|','|---|---|---|---|---|---|---|'])
        for label,coeff in [('B-A',{'B':1,'A':-1}),('C-A',{'C':1,'A':-1}),('D-A',{'D':1,'A':-1}),
                            ('D-C',{'D':1,'C':-1}),('D-solo',{'D':1,'solo':-1}),('interaction',{'D':1,'C':-1,'B':-1,'A':1})]:
            line=[label]
            for k in ('F','R','S','truncated','terminal_truncation','rejected'):
                values=[sum(coeff.get(r['arm'],0)*metrics(r)[k] for r in rows if r['task']==spec['index'])/3 for spec in specs]
                rng=random.Random(144)
                ci=sorted(st.mean(rng.choices(values,k=len(values))) for _ in range(2000)) if len(values)>1 else []
                line.append(f'{st.mean(values):.5f}'+(f' [{ci[49]:.4f},{ci[1949]:.4f}]' if ci else ' [NA]'))
            out.append('|'+'|'.join(line)+'|')
        out.extend(['','|arm|stage|initial|spent|returned|granted|reused|left|truncated|','|---|---|---|---|---|---|---|---|---|'])
        for arm in z:
            plans0=[r['budget']['stages'] for r in rows if r['arm']==arm]
            for k in plans0[0]:
                out.append('|'+arm+'|'+k+'|'+''.join(f'{st.mean(v[k][f] for v in plans0):.3f}|' for f in ('initial','spent','returned','granted','reused','left','truncated')))
        out.append('')
    tmp=root/'report.tmp';tmp.write_text('\n'.join(out)+'\n');tmp.replace(root/'report.md')
if __name__=='__main__':report(Path(__file__).resolve().parents[1]/'budget4')
