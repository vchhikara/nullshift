"""Transparent train-only categorical model, batch features and rank calibration."""
from collections import Counter, defaultdict
import numpy as np
from .twin import ATTRS

class TransitionModel:
    def __init__(self):
        self.counts=Counter(); self.totals=Counter(); self.vocab=defaultdict(set)
    def learn(self, b):
        if b.fault: raise ValueError('cannot train on known corrupt batch')
        for e in b.events:
            self.counts[e.attr,e.old,e.new]+=1
            self.totals[e.attr,e.old]+=1
            self.vocab[e.attr].add(e.new)
    def surprise(self,e):
        # A fixed unseen bucket prevents query-dependent vocabulary denominators.
        k=len(self.vocab[e.attr])+1
        return -np.log((self.counts[e.attr,e.old,e.new]+1)/(self.totals[e.attr,e.old]+k))

FEATURES = tuple('rate_'+a for a in ATTRS)+('employee_rate','max_cohort_rate','max_target_share','multi_attr_share','mean_surprise','max_surprise','missing_rate')

def features(b,tm):
    counts=Counter(e.attr for e in b.events)
    emps=Counter(e.employee for e in b.events)
    cohorts=defaultdict(set)
    for e in b.events: cohorts[e.cohort].add(e.employee)
    max_cohort=max((len(ids)/max(1,int(b.cohort_exposure[c])) for c,ids in cohorts.items()),default=0)
    target=Counter((e.attr,e.new) for e in b.events)
    m=len(b.events); u=len(emps)
    surprises=[tm.surprise(e) for e in b.events]
    return np.array([counts[a]/b.exposure for a in ATTRS]+[u/b.exposure,max_cohort,
        max(target.values(),default=0)/max(1,m),sum(v>1 for v in emps.values())/max(1,u),
        np.mean(surprises) if m else 0,max(surprises,default=0),sum(e.new<0 for e in b.events)/b.exposure],float)

class Robust:
    def fit(self,X,days,n):
        self.models={}
        for d in range(7):
            x=X[np.asarray(days)%7==d]
            if len(x)<12: x=X
            med=np.median(x,axis=0); mad=1.4826*np.median(np.abs(x-med),axis=0)
            # Measurement-scale floors; not detection thresholds. Zero count feature
            # has finite resolution 1/n; dimensionless ratios have fixed small floor.
            floor=np.array([1/n]*7+[.01,.01,.1,.1,1/n])
            self.models[d]=(med,np.maximum(mad,floor))
        return self
    def detail(self,x,d):
        med,scale=self.models[d%7]; return np.abs((x-med)/scale)
    def score(self,X,days):
        return np.array([max(self.detail(x,int(d))) for x,d in zip(X,days)])

class Rank:
    def fit(self,s):
        self.ref=np.sort(np.asarray(s,float));
        if len(self.ref)==0: raise ValueError('empty calibration')
        return self
    def score(self,s):
        # conservative tie handling; 0 means not extreme, max < 1
        s=np.asarray(s,float)
        return np.searchsorted(self.ref,s,side='left')/(len(self.ref)+1)
