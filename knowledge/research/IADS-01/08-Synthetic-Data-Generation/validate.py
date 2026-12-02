#!/usr/bin/env python3
"""Verify the fixture's internal consistency and deterministic regeneration."""
import collections, csv, hashlib, json, tempfile
from pathlib import Path
from generate import generate,ATTRS

def read(p):
    with p.open(newline='',encoding='utf-8') as f:return list(csv.DictReader(f))
def check(root):
    base=read(root/'population.csv'); meta=read(root/'batch_metadata.csv'); labels=read(root/'batch_labels.csv'); observed=read(root/'observed_events.csv'); truth=read(root/'intended_events.csv')
    assert len(base)==len({x['identity_id'] for x in base})==3000
    assert len(meta)==len(labels)==420
    assert len({r['batch_id'] for r in meta})==420
    assert all(z['fault']=='0' for z in labels[:300])
    assert sum(int(z['fault']) for z in labels[300:])==14
    state={x['identity_id']:dict(x) for x in base}; bytruth=collections.defaultdict(list); byobs=collections.defaultdict(list)
    for e in truth:bytruth[e['batch_id']].append(e)
    for e in observed:byobs[e['batch_id']].append(e)
    assert len({e['event_id'] for e in truth})==len(truth)
    for m,l in zip(meta,labels):
        bid=m['batch_id']; assert bid==l['batch_id'];assert sum(x['employment_status']=='active' for x in state.values())==int(m['eligible_population'])
        for e in bytruth[bid]:
            rec=state[e['identity_id']];a=e['attribute'];assert a in ATTRS;assert rec[a]==e['before'],(bid,e);rec[a]=e['after']
        assert len(bytruth[bid])==int(l['intended_rows']);assert len(byobs[bid])==int(l['observed_rows'])
        for e in byobs[bid]:assert e['identity_id'] in state
        if l['scenario']=='mass_title':assert len({e['identity_id'] for e in byobs[bid] if e['after']=='EXECUTIVE_ERR'})==1000
        if l['scenario']=='duplicate_replay':assert len({e['event_id'] for e in byobs[bid]})<len(byobs[bid])
        if l['scenario']=='incomplete_feed':assert not byobs[bid] and m['delivery_complete']=='0'
    with tempfile.TemporaryDirectory() as tmp:
        other=Path(tmp);generate(other)
        for p in root.iterdir():assert p.read_bytes()==(other/p.name).read_bytes(),p.name
    result={'population':len(base),'daily_batches':len(labels),'observed_event_rows':len(observed),'intended_event_rows':len(truth),'fault_batches':sum(int(z['fault']) for z in labels),'scenario_counts':dict(collections.Counter(z['scenario'] for z in labels)),'checks':['unique identity and batch IDs','known-clean train and calibration partitions','truth replay before-value and exposure consistency','batch row-count consistency','1,000 distinct injected designation changes','duplicate replay','incomplete feed','all fixture files byte-identical on deterministic regeneration'],'result':'PASS'}
    print(json.dumps(result,indent=2));return result
if __name__=='__main__':
    p=Path(__file__).parent;result=check(p/'fixture');(p/'VALIDATION.json').write_text(json.dumps(result,indent=2)+'\n')
