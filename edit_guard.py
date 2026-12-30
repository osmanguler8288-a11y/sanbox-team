"""Fail closed at the source boundary; never execute arbitrary edits in the scheduler."""
import json
def syntax(source):
    for path,lines in source.items():
        try:compile('\n'.join(lines)+'\n',path,'exec',dont_inherit=True)
        except (SyntaxError,ValueError,OverflowError,RecursionError) as err:
            raise ValueError(f'{path} line {getattr(err,"lineno","?")}: {str(err)[:130]}') from err

def apply(source,raw,scope,finish='stop'):
    if finish!='stop':raise ValueError('response incomplete; use fewer edits')
    payload=json.loads(raw)
    if not isinstance(payload,dict) or not isinstance(payload.get('edits'),list):raise ValueError('expected edits array')
    edits=payload['edits'];out={n:lines.copy() for n,lines in source.items()}
    for edit in edits:
        if not isinstance(edit,dict) or type(edit.get('file')) is not int or edit['file'] not in scope:raise ValueError('file outside assignment')
        a,b=edit.get('start'),edit.get('end')
        name=list(source)[edit['file']]
        if type(a) is not int or type(b) is not int or not 1<=a<=b<=len(source[name]):
            raise ValueError(f'{name}: require 1 <= start <= end <= {len(source[name])}')
        if not isinstance(edit.get('lines'),list) or not all(isinstance(s,str) for s in edit['lines']):raise ValueError('expected replacement lines')
    for n in scope:
        name=list(source)[n];limit=len(source[name])+1
        for e in sorted([e for e in edits if e['file']==n],key=lambda e:-e['start']):
            if e['end']>=limit:raise ValueError('overlapping ranges, combine them into one')
            out[name][e['start']-1:e['end']]=[part for v in e['lines'] for part in (v.splitlines() or [''])]
            limit=e['start']
    syntax(out)
    return out
def better(a,b):
    # Rank by public test outcomes only. No reference patch or private labels.
    return (len(a),sum(v=='passed' for v in a.values()))>(len(b),sum(v=='passed' for v in b.values()))
def advice(raw,finish):
    try:a=json.loads(raw)
    except ValueError:return None
    if finish!='stop' or not isinstance(a,dict) or not isinstance(a.get('findings'),list):return None
    if not all(isinstance(v,str) for v in a['findings']):return None
    return '\n'.join(a['findings'])[:1000]
