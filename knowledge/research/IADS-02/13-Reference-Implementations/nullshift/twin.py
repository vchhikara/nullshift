"""Seeded, stateful sparse HR delta simulator. Truth is NOT a detector input."""
from dataclasses import dataclass
import numpy as np

ATTRS = ('designation', 'department', 'manager', 'location', 'status')
@dataclass(frozen=True)
class Event:
    employee: int
    cohort: int
    attr: str
    old: int
    new: int
    fault: bool = False

@dataclass
class Batch:
    day: int
    exposure: int
    cohort_exposure: np.ndarray
    events: list[Event]
    family: str
    planned: bool
    @property
    def fault(self):
        return any(e.fault for e in self.events)

# Scheduled by phase, independently from event scores. Train/calibration clean;
# validation/test have distinct deterministic fault positions and stochastic severity.
FAMILIES = ('bulk_designation', 'department_mapping', 'manager_misroute',
            'correlated', 'gradual', 'missing', 'lookalike_restructure')

def stream(n=1000, seed=41, days=420, base_rate=.004, severity=1.0, drift=.20):
    if n < 100 or days < 1 or not (0 < base_rate < .1) or severity <= 0:
        raise ValueError('invalid simulator config')
    rng = np.random.default_rng(seed)
    dept_count = min(30, max(4, n//100))
    weights = rng.dirichlet(np.full(dept_count, 4.0))
    dept = rng.choice(dept_count, n, p=weights)
    titles = rng.integers(0, 6, n)
    managers = rng.integers(0, max(2,n//25), n)
    # Manager IDs are a separate stable pool. Graph validation is specified, not simulated here.
    loc = (dept % 5 + rng.integers(0,2,n)) % 5
    status = np.ones(n, dtype=int)
    state = dict(zip(ATTRS, (titles,dept,managers,loc,status)))
    def sample(k, pool=None):
        pool = n if pool is None else pool
        size = pool if isinstance(pool,int) else len(pool)
        return rng.choice(pool, min(max(0,k),size), replace=False)
    for day in range(days):
        exposure = int(np.count_nonzero(status))
        # Cohort is defined by pre-batch department. Active+inactive observed employees
        # are all eligible for status changes; denominator used here is enrolled population.
        cohort = dept.copy()
        events = []
        used = set()
        def emit(i, a, new, fault=False):
            i, new = int(i), int(new)
            old = int(state[a][i])
            if old == new or (i,a) in used:
                return
            used.add((i,a)); events.append(Event(i,int(cohort[i]),a,old,new,fault))
            if not fault:
                state[a][i] = new
        weekday = day % 7
        mult = (.6 if weekday >= 5 else 1.15) * (1+.23*np.sin(2*np.pi*day/365))
        mult *= 1 + drift * max(0, day-280)/max(1,days-280)
        count = min(n, int(rng.poisson(n*base_rate*mult)))
        for i in sample(count):
            a = rng.choice(ATTRS, p=[.42,.18,.16,.14,.10])
            old = int(state[a][i])
            if a == 'designation':
                new = (old + (1 if old < 5 else -1))
            elif a == 'department': new = (old+int(rng.integers(1,dept_count)))%dept_count
            elif a == 'manager': new = (old+1)%max(2,n//25)
            elif a == 'location': new = (old+1)%5
            else: new = 1-old
            emit(i,a,new)
            if a=='department' and rng.random()<.55: emit(i,'manager',(int(managers[i])+1)%max(2,n//25))
        # Rare genuine reorganizations occur in all periods; same transformation as
        # lookalike corruption, so observing data cannot identify intent.
        family, planned = 'routine', False
        if day % 37 == 19:
            family, planned = 'legitimate_restructure', True
            d = int(rng.integers(dept_count)); pool = np.flatnonzero(cohort==d)
            k = max(2,int(n*rng.uniform(.004,.025)))
            for i in sample(k,pool):
                emit(i,'department',(d+1)%dept_count)
                emit(i,'manager',(int(managers[i])+1)%max(2,n//25))
        if day % 53 == 31 and not planned:
            family, planned = 'legitimate_promotion', True
            for i in sample(max(2,int(n*rng.uniform(.005,.035)))):
                emit(i,'designation',min(5,int(titles[i])+1))
        # Fault bursts, spread across validation and test; gradual episodes have
        # adjacent days. Source overlay is repaired after each day, not learned by truth.
        if day>=260:
            phase = (day-260)%40
            mapping = {3:'bulk_designation',8:'department_mapping',13:'manager_misroute',
                       17:'correlated',22:'gradual',23:'gradual',24:'gradual',25:'gradual',
                       29:'missing',34:'lookalike_restructure'}
            if phase in mapping:
                family, planned = mapping[phase], False
                frac = rng.uniform(.003,.055)*severity
                if family=='gradual': frac = (.001+.0015*(phase-22))*severity
                k=max(2,min(n,int(n*frac)))
                if family=='lookalike_restructure':
                    d=int(rng.integers(dept_count)); pool=np.flatnonzero(cohort==d)
                    k=max(2,int(n*rng.uniform(.004,.025)*severity))
                    for i in sample(k,pool):
                        emit(i,'department',(d+1)%dept_count,True)
                        emit(i,'manager',(int(managers[i])+1)%max(2,n//25),True)
                else:
                    for i in sample(k):
                        if family=='bulk_designation': emit(i,'designation',3,True)
                        elif family=='department_mapping': emit(i,'department',0,True)
                        elif family=='manager_misroute': emit(i,'manager',0,True)
                        elif family=='missing': emit(i,'location',-1,True)
                        elif family=='correlated':
                            emit(i,'department',1,True); emit(i,'location',2,True)
                        else: emit(i,'designation',(int(titles[i])+2)%6,True)
        yield Batch(day,n,np.bincount(cohort,minlength=dept_count),events,family,planned)
