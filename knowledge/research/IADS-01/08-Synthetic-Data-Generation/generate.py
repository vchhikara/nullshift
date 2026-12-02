#!/usr/bin/env python3
"""NullShift original synthetic experiment. Python 3.9+ standard library only."""
import argparse, csv, datetime as dt, json, random, collections
from pathlib import Path

FIELDS=['event_id','batch_id','identity_id','attribute','before','after','effective_date','receipt_date','department_before']
ATTRS=['designation','department','manager','location','employment_status']
DEPTS=['ENG','FIN','OPS','SALES','LEGAL','HR']
TITLES=['associate','specialist','senior','lead','principal']
LOC=['NORTH','SOUTH','EAST','WEST']

def write(path, fields, rows):
    with path.open('w',newline='',encoding='utf-8') as h:
        c=csv.DictWriter(h,fieldnames=fields,lineterminator='\n'); c.writeheader(); c.writerows(rows)

def generate(out,seed=1739,days=420,n=3000):
    if n<1200 or days!=420: raise ValueError('fixture requires >=1200 identities and 420 days')
    out.mkdir(parents=True,exist_ok=True); rng=random.Random(seed); start=dt.date(2024,1,1)
    ids=[f'E{x:06}' for x in range(n)]; managers=ids[:30]; workers=ids[30:]; pop={}
    for i,emp in enumerate(ids):
        dept=DEPTS[i%len(DEPTS)] if i<30 else rng.choice(DEPTS)
        choices=[m for j,m in enumerate(managers) if DEPTS[j%len(DEPTS)]==dept]
        pop[emp]=dict(identity_id=emp,designation='lead' if i<30 else rng.choice(TITLES[:3]),department=dept,manager='' if i<30 else rng.choice(choices),location=rng.choice(LOC),employment_status='active' if i<30 or rng.random()>.08 else 'inactive')
    write(out/'population.csv',['identity_id']+ATTRS,pop.values())
    observed=[]; intended=[]; labels=[]; serial=0
    episodes={301:'mass_title',312:'correlated_corruption',322:'missing_attributes',331:'duplicate_replay',340:'delayed_sync',349:'bulk_corruption',358:'legitimate_title_revision',367:'legitimate_reorg',376:'legitimate_relocation',385:'legitimate_acquisition',400:'incomplete_feed'}
    for day in range(days):
        date=start+dt.timedelta(days=day); ds=date.isoformat(); bid=f'B{day:04}'; scenario=episodes.get(day,'gradual_corruption' if 390<=day<=396 else 'normal')
        eligible=[x for x in workers if pop[x]['employment_status']=='active']; exposure=sum(v['employment_status']=='active' for v in pop.values()); inactive=[x for x in workers if pop[x]['employment_status']=='inactive']
        truth=[]; faults=[]
        def emit(emp,attr,new,mutate=True,eff=ds):
            nonlocal serial
            old=pop[emp][attr]
            if old==new:return None
            serial+=1; row=dict(event_id=f'EV{serial:08}',batch_id=bid,identity_id=emp,attribute=attr,before=old,after=new,effective_date=eff,receipt_date=ds,department_before=pop[emp]['department']); (truth if mutate else faults).append(row)
            if mutate:pop[emp][attr]=new
            return row
        def pick(pool,k):return rng.sample(pool,min(len(pool),k))
        def alt(options,old):return rng.choice([x for x in options if x!=old])
        weekday=date.weekday()<5; scale=1 if weekday else .2; seasonal=1.6 if date.month in [1,4,7,10] and date.day<8 else 1
        for emp in pick(eligible,round(rng.randint(6,18)*scale*seasonal)):
            title=pop[emp]['designation']; emit(emp,'designation',TITLES[min(TITLES.index(title)+1,len(TITLES)-1)] if title in TITLES else 'senior')
        for emp in pick(eligible,round(rng.randint(3,11)*scale)):
            new=alt(DEPTS,pop[emp]['department']); emit(emp,'department',new); emit(emp,'manager',rng.choice([m for j,m in enumerate(managers) if DEPTS[j%len(DEPTS)]==new]))
        for emp in pick(eligible,round(rng.randint(2,9)*scale)):
            choices=[m for j,m in enumerate(managers) if DEPTS[j%len(DEPTS)]==pop[emp]['department']]; emit(emp,'manager',alt(choices,pop[emp]['manager']))
        for emp in pick(eligible,round(rng.randint(1,5)*scale)):emit(emp,'location',alt(LOC,pop[emp]['location']))
        for emp in pick(eligible,round(rng.randint(0,5)*scale*seasonal)):emit(emp,'employment_status','inactive')
        for emp in pick(inactive,round(rng.randint(0,7)*scale*seasonal)):emit(emp,'employment_status','active')
        active=[x for x in workers if pop[x]['employment_status']=='active']
        if scenario=='mass_title':
            for emp in pick(active,1000):emit(emp,'designation','EXECUTIVE_ERR',False)
        elif scenario=='correlated_corruption':
            for emp in pick(active,80):
                emit(emp,'designation','DIRECTOR_ERR',False);emit(emp,'department','UNMAPPED_ERR',False);emit(emp,'manager','MISSING_MANAGER_ERR',False)
        elif scenario=='missing_attributes':
            for emp in pick(active,60):emit(emp,'location','<NULL>',False)
        elif scenario=='duplicate_replay':
            prior=[x for x in observed if x['batch_id']==f'B{day-1:04}'];faults.extend({**x,'batch_id':bid,'receipt_date':ds} for x in prior);faults.extend(dict(x) for x in truth[:5])
        elif scenario=='delayed_sync':
            past=(date-dt.timedelta(days=14)).isoformat()
            for emp in pick(active,80):emit(emp,'location',alt(LOC,pop[emp]['location']),False,past)
        elif scenario=='bulk_corruption':
            for emp in pick(active,350):emit(emp,'employment_status','inactive',False)
        elif scenario=='legitimate_title_revision':
            for emp in pick(active,1000):emit(emp,'designation','principal' if pop[emp]['designation']!='principal' else 'lead')
        elif scenario=='legitimate_reorg':
            for emp in pick([x for x in active if pop[x]['department']=='OPS'],250):
                emit(emp,'department','ENG');emit(emp,'manager',rng.choice([m for j,m in enumerate(managers) if DEPTS[j%len(DEPTS)]=='ENG']))
        elif scenario=='legitimate_relocation':
            for emp in pick([x for x in active if pop[x]['location']=='NORTH'],220):emit(emp,'location','WEST')
        elif scenario=='legitimate_acquisition':
            for emp in pick([x for x in workers if pop[x]['employment_status']=='inactive'],180):emit(emp,'employment_status','active')
        elif scenario=='gradual_corruption':
            for emp in pick(active,3+3*(day-390)):emit(emp,'designation','BAND_ERR',False)
        intended.extend(truth)
        seen=[] if scenario=='incomplete_feed' else truth+faults
        observed.extend(seen)
        y=int(scenario not in ('normal','legitimate_title_revision','legitimate_reorg','legitimate_relocation','legitimate_acquisition'))
        labels.append(dict(batch_id=bid,date=ds,eligible_population=exposure,delivery_complete=int(scenario!='incomplete_feed'),scenario=scenario,fault=y,injected_rows=len(faults),intended_rows=len(truth),observed_rows=len(seen),split='train' if day<180 else 'calibration' if day<300 else 'test'))
    write(out/'observed_events.csv',FIELDS,observed);write(out/'intended_events.csv',FIELDS,intended);write(out/'batch_labels.csv',list(labels[0]),labels); metadata_fields=['batch_id','date','eligible_population','delivery_complete'];write(out/'batch_metadata.csv',metadata_fields,[{k:z[k] for k in metadata_fields} for z in labels])
    (out/'generation-config.json').write_text(json.dumps(dict(seed=seed,days=days,initial_identities=n,start_date=str(start),synthetic=True,attributes=ATTRS,exposure='active employees before daily mutations',scenario_schedule=episodes,gradual_days=list(range(390,397))),indent=2)+'\n')
    return len(observed),len(intended),len(labels)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=Path(__file__).parent/'fixture');p.add_argument('--seed',type=int,default=1739);p.add_argument('--population',type=int,default=3000);a=p.parse_args(); print(generate(a.out,a.seed,n=a.population))
