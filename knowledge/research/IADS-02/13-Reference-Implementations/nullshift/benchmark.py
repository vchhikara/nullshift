"""Offline, fixed temporal train/calibration/validation/test synthetic experiment."""
import argparse, json, time, platform, sys, resource, csv
from pathlib import Path
import numpy as np
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, precision_recall_curve, auc
from .twin import stream
from .detect import TransitionModel, features, Robust, Rank, FEATURES

def metrics(y,s,threshold):
    y=np.asarray(y,bool); s=np.asarray(s,float); p=s>=threshold
    tp=int((p&y).sum()); fp=int((p&~y).sum()); tn=int((~p&~y).sum()); fn=int((~p&y).sum())
    div=lambda a,b: a/b if b else None
    if y.any() and not y.all():
        prec,rec,_=precision_recall_curve(y,s)
        ap=float(average_precision_score(y,s)); pr_auc=float(auc(rec,prec))
    else: ap=pr_auc=None
    return dict(tp=tp,fp=fp,tn=tn,fn=fn,precision=div(tp,tp+fp),recall=div(tp,tp+fn),
                false_quarantine_rate=div(fp,fp+tn),false_negative_rate=div(fn,fn+tp),
                average_precision=ap,pr_auc_trapezoid=pr_auc,review_batches=int(p.sum()))

def tune(y,s,budget):
    # Fit only on validation labels; include no-review boundary. Tie: fewer false alarms,
    # higher threshold. Empirical workload budget is illustrative, not production target.
    y=np.asarray(y,bool); s=np.asarray(s,float)
    if not np.isfinite(s).all() or not (~y).any(): raise ValueError('validation requires finite scores and negatives')
    # Group tied values, exact O(N log N) threshold sweep. Equivalent to enumerating
    # all observed thresholds, plus the always-pass boundary above the maximum.
    order=np.argsort(-s,kind='stable'); v=s[order]; truth=y[order]
    ends=np.r_[np.flatnonzero(v[:-1]!=v[1:]),len(v)-1]
    tp=np.cumsum(truth)[ends]; fp=np.cumsum(~truth)[ends]
    best=(0,0,float(np.nextafter(v[0],np.inf)))
    negatives=int((~y).sum())
    for i,t,f in zip(ends,tp,fp):
        if f/negatives <= budget:
            best=max(best,(int(t),-int(f),float(v[i])))
    return best[2]

def run(n,seed,output,base_rate=.004,severity=1.,drift=.2,budget=.1):
    t0=time.perf_counter(); tm=TransitionModel(); train=[]; xs=[]; ys=[]; ds=[]; fam=[]; total=0; event_scores=[]; event_labels=[]; event_days=[]
    for b in stream(n,seed,420,base_rate,severity,drift):
        total+=len(b.events)
        if b.day<160:
            train.append(b); tm.learn(b)
            continue
        xs.append(features(b,tm)); ys.append(b.fault); ds.append(b.day); fam.append(b.family)
        if b.day>=260:
            for e in b.events:
                event_scores.append(float(tm.surprise(e))); event_labels.append(e.fault); event_days.append(b.day)
    X0=np.stack([features(b,tm) for b in train]); X=np.stack(xs); y=np.array(ys); d=np.array(ds); f=np.array(fam)
    robust=Robust().fit(X0,[b.day for b in train],n)
    forest=IsolationForest(n_estimators=160,random_state=seed,n_jobs=1,contamination='auto').fit(X0)
    raw={'designation_rate_only':X[:,0], 'robust':robust.score(X,d), 'isolation_forest':-forest.score_samples(X)}
    cal1=(d>=160)&(d<210); cal2=(d>=210)&(d<260); val=(d>=260)&(d<320); test=d>=320
    assert not y[cal1|cal2].any()
    scores={k:Rank().fit(v[cal1]).score(v) for k,v in raw.items()}
    fused=np.maximum(scores['robust'],scores['isolation_forest'])
    scores['ensemble']=Rank().fit(fused[cal2]).score(fused)
    results={}; output=Path(output); output.mkdir(parents=True,exist_ok=True)
    thresholds={}
    for name,s in scores.items():
        th=tune(y[val],s[val],budget); thresholds[name]=th
        m=metrics(y[test],s[test],th)
        m['threshold']=th; m['validation']=metrics(y[val],s[val],th)
        m['families']={str(k):{'batches':int((test&(f==k)).sum()),'fault_batches':int((test&(f==k)&y).sum()),
            'flagged':int((test&(f==k)&(s>=th)).sum())} for k in sorted(set(f[test]))}
        # Episode delay for contiguous corrupted days, censored if never detected.
        episodes=[]; start=None; found=None; end=None
        for day,truth,flag in zip(d[test],y[test],s[test]>=th):
            if truth:
                if start is None: start=int(day); found=None
                end=int(day)
                if flag and found is None: found=int(day)
            elif start is not None:
                episodes.append({'start':start,'end':end,'delay_days':None if found is None else found-start}); start=None
        if start is not None: episodes.append({'start':start,'end':end,'delay_days':None if found is None else found-start})
        m['episodes']=episodes; results[name]=m
    ed=np.asarray(event_days); es=np.asarray(event_scores); ey=np.asarray(event_labels,bool)
    # Different grain, independent threshold from validation; no batch label broadcast.
    eth=tune(ey[ed<320],es[ed<320],budget)
    event_metric=metrics(ey[ed>=320],es[ed>=320],eth); event_metric['threshold']=eth
    with (output/'batch_scores.csv').open('w',newline='') as fp:
        w=csv.writer(fp); w.writerow(['day','family','fault','split']+list(scores)+['ensemble_decision'])
        for i,day in enumerate(d):
            split='cal1' if day<210 else 'cal2' if day<260 else 'validation' if day<320 else 'test'
            w.writerow([day,f[i],int(y[i]),split]+[float(s[i]) for s in scores.values()]+[int(scores['ensemble'][i]>=thresholds['ensemble']) if day>=260 else ''])
    result=dict(config=dict(n=n,seed=seed,days=420,base_rate=base_rate,severity=severity,drift=drift,validation_false_quarantine_budget=budget),
                split={'train':[0,159],'cal1':[160,209],'cal2':[210,259],'validation':[260,319],'test':[320,419]},
                environment=dict(python=sys.version,numpy=np.__version__,sklearn=sklearn.__version__,platform=platform.platform()),
                events=total,features=list(FEATURES),batch_models=results,event_transition_baseline=event_metric,
                wall_seconds=time.perf_counter()-t0,process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                caveat='Synthetic fault-label classification; no production validation; RSS includes Python/dependencies; latency is whole offline run, not ingest-to-gate.')
    (output/'result.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n'); return result

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--n',type=int,default=1000); p.add_argument('--seed',type=int,default=41); p.add_argument('--out',required=True); p.add_argument('--severity',type=float,default=1.); p.add_argument('--base-rate',type=float,default=.004); p.add_argument('--drift',type=float,default=.2); p.add_argument('--budget',type=float,default=.1)
    a=p.parse_args(); r=run(a.n,a.seed,a.out,a.base_rate,a.severity,a.drift,a.budget); print(json.dumps({'n':a.n,'seed':a.seed,'wall_seconds':r['wall_seconds'],'batch_models':{k:{x:v[x] for x in ('tp','fp','fn','tn','average_precision')} for k,v in r['batch_models'].items()}},indent=2))
