"""Aggregate completed main runs without selecting a winner or hiding failures."""
import csv, json, statistics
from pathlib import Path
root=Path(__file__).parent/'evidence'
files=sorted(root.glob('n*-s*/result.json'))
by_n={}
for p in files:
    r=json.loads(p.read_text()); by_n.setdefault(r['config']['n'],[]).append(r)
with (root/'aggregate-batch-metrics.csv').open('w',newline='') as f:
    w=csv.writer(f); w.writerow(['population','runs','model','tp','fp','fn','tn','pooled_recall','pooled_false_quarantine_rate','pooled_precision','mean_average_precision','mean_pr_auc_trapezoid'])
    for n,rs in sorted(by_n.items()):
        for k in rs[0]['batch_models']:
            ms=[r['batch_models'][k] for r in rs]
            tp,fp,fn,tn=[sum(m[c] for m in ms) for c in ('tp','fp','fn','tn')]
            div=lambda a,b:a/b if b else None
            w.writerow([n,len(rs),k,tp,fp,fn,tn,div(tp,tp+fn),div(fp,fp+tn),div(tp,tp+fp),statistics.mean(m['average_precision'] for m in ms),statistics.mean(m['pr_auc_trapezoid'] for m in ms)])
with (root/'aggregate-event-metrics.csv').open('w',newline='') as f:
    w=csv.writer(f); w.writerow(['population','runs','model','tp','fp','fn','tn','pooled_recall','pooled_false_flag_rate','pooled_precision','mean_average_precision'])
    for n,rs in sorted(by_n.items()):
        ms=[r['event_transition_baseline'] for r in rs]; tp,fp,fn,tn=[sum(m[c] for m in ms) for c in ('tp','fp','fn','tn')]
        w.writerow([n,len(rs),'transition_surprise',tp,fp,fn,tn,tp/(tp+fn),fp/(fp+tn),tp/(tp+fp),statistics.mean(m['average_precision'] for m in ms)])
with (root/'aggregate-family-counts.csv').open('w',newline='') as f:
    w=csv.writer(f); w.writerow(['population','seed','model','family','batches','fault_batches','flagged'])
    for n,rs in sorted(by_n.items()):
        for r in rs:
            for model,m in r['batch_models'].items():
                for family,d in m['families'].items():
                    w.writerow([n,r['config']['seed'],model,family,d['batches'],d['fault_batches'],d['flagged']])
print('Aggregated',len(files),'completed main runs')
