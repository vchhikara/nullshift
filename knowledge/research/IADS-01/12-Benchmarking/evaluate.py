#!/usr/bin/env python3
"""Synthetic batch detector experiment. No test labels used for fit/calibration."""
import argparse, collections, csv, datetime as dt, json, math, statistics as st
from pathlib import Path

def read(path):
    with path.open(newline='',encoding='utf-8') as f:return list(csv.DictReader(f))
def save(path, rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n'); w.writeheader();w.writerows(rows)
ATTR=['designation','department','manager','location','employment_status']
FEATURES=['unique_rate']+[f'{a}_rate' for a in ATTR]+['duplicate_rate','replay_rate','late_rate','null_rate','transition_concentration','department_concentration','multi_attribute_rate','incomplete']
VOLUME=['unique_rate']

def features(dataset):
    # Input metadata is available at scoring time; no scenario/fault/intended counts read here.
    meta=read(dataset/'batch_metadata.csv'); by=collections.defaultdict(list)
    for event in read(dataset/'observed_events.csv'):by[event['batch_id']].append(event)
    previous=set(); result=[]
    for m in meta:
        b=m['batch_id']; rows=by[b]; date=dt.date.fromisoformat(m['date']); n=max(1,int(m['eligible_population'])); ids=set(); seen=set(); unique_rows=[]; duplicate=0; replay=0
        for e in rows:
            eid=e['event_id']
            if eid in seen:duplicate+=1;continue
            seen.add(eid)
            if eid in previous:replay+=1
            unique_rows.append(e);ids.add(e['identity_id'])
        previous.update(seen)
        attrs=collections.defaultdict(set); uattrs=collections.defaultdict(set); transitions=collections.Counter(); departments=collections.Counter()
        for e in unique_rows:
            attrs[e['attribute']].add(e['identity_id']);uattrs[e['identity_id']].add(e['attribute']);transitions[(e['attribute'],e['before'],e['after'])]+=1;departments[e['department_before']]+=1
        d=max(1,len(unique_rows)); row=dict(batch_id=b,date=m['date'],weekend=int(date.weekday()>=5),unique_rate=len(ids)/n)
        row.update({f'{a}_rate':len(attrs[a])/n for a in ATTR});row.update(duplicate_rate=duplicate/max(1,len(rows)),replay_rate=replay/d,late_rate=sum((date-dt.date.fromisoformat(e['effective_date'])).days>1 for e in unique_rows)/d,null_rate=sum(e['after']=='<NULL>' for e in unique_rows)/d,transition_concentration=max(transitions.values(),default=0)/d,department_concentration=max(departments.values(),default=0)/d,multi_attribute_rate=sum(len(v)>1 for v in uattrs.values())/max(1,len(ids)),incomplete=1-int(m['delivery_complete']))
        result.append(row)
    return result

def robust_fit(train,features):
    out={}
    for g in (0,1):
        for f in features:
            v=[float(r[f]) for r in train if r['weekend']==g];m=st.median(v); mad=st.median(abs(x-m) for x in v)
            floor=0.001 if f.endswith('_rate') else .02
            out[g,f]=m,max(1.4826*mad,floor)
    return out

def robust_score(r,model,features):
    z={f:abs(float(r[f])-model[r['weekend'],f][0])/model[r['weekend'],f][1] for f in features}; top=max(z,key=z.get)
    return z[top],top

def metric(pred,truth):
    tp=sum(p and y for p,y in zip(pred,truth)); fp=sum(p and not y for p,y in zip(pred,truth)); tn=sum(not p and not y for p,y in zip(pred,truth)); fn=sum(not p and y for p,y in zip(pred,truth));return dict(tp=tp,fp=fp,tn=tn,fn=fn,precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,false_hold_rate=fp/(fp+tn) if fp+tn else None)

def main(dataset,out):
    out.mkdir(exist_ok=True,parents=True); X=features(dataset); assert len(X)==420
    train,cal,test=X[:180],X[180:300],X[300:];alpha=.05
    save(out/'batch_features.csv',X)
    models={}
    for name,cols in [('volume_mad',VOLUME),('multifeature_mad',FEATURES)]:
        fit=robust_fit(train,cols);models[name]=[robust_score(r,fit,cols) for r in cal+test]
    sklearn_version=None
    try:
        from sklearn.ensemble import IsolationForest
        import sklearn
        sklearn_version=sklearn.__version__
        cols=['weekend']+FEATURES; model=IsolationForest(n_estimators=100,max_samples='auto',random_state=1739,n_jobs=1,contamination='auto')
        model.fit([[r[k] for k in cols] for r in train]);scores=-model.score_samples([[r[k] for k in cols] for r in cal+test]);models['isolation_forest']=[(float(s),'not attributed') for s in scores]
    except ImportError:pass
    # Read scenario labels only after scores exist.
    labels=read(dataset/'batch_labels.csv'); assert all(int(z['fault'])==0 for z in labels[:300]); y=[int(z['fault']) for z in labels[300:]]
    scored=[]; metrics={}
    for name,values in models.items():
        calvalues=[x[0] for x in values[:120]];pred=[]
        for x,(a,top),lab in zip(test,values[120:],labels[300:]):
            p=(1+sum(s>=a for s in calvalues))/(len(calvalues)+1); flag=int(p<=alpha);pred.append(flag)
            scored.append(dict(model=name,batch_id=x['batch_id'],date=x['date'],scenario=lab['scenario'],fault=lab['fault'],raw_score=f'{a:.12g}',empirical_p=f'{p:.12g}',hold=flag,top_feature=top))
        metrics[name]=metric(pred,y)
    metrics['always_release']=metric([0]*len(y),y); metrics['always_hold']=metric([1]*len(y),y)
    save(out/'test_scores.csv',scored)
    report=dict(synthetic=True,train_days=len(train),calibration_days=len(cal),test_days=len(test),test_fault_days=sum(y),alpha=alpha,calibration_note='Empirical rank rule; no coverage guarantee under serial dependence; exploratory operating point, not universal threshold.',sklearn_version=sklearn_version,metrics=metrics)
    (out/'metrics.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--dataset',type=Path,default=Path(__file__).parent.parent/'08-Synthetic-Data-Generation'/'fixture');p.add_argument('--out',type=Path,default=Path(__file__).parent/'results');a=p.parse_args();main(a.dataset,a.out)
