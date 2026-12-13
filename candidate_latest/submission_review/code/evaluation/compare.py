"""Audit allocation differences against a prior run, with a separate uncertainty queue."""
import argparse,csv,json,re,zipfile
from pathlib import Path
CODE=Path(__file__).resolve().parents[1]
ROOT=CODE.parent

def alloc(row):
    return sorted((a['ad_variant_id'],a['scope']['scope_id'],a['allocation_usd']) for a in json.loads(row['allocations_json']))
def format_plan(row):
    return ' / '.join(f'{a} in {s} USD {v:g}' for a,s,v in alloc(row)) or 'Hold'
def load(path):
    with path.open(encoding='utf-8') as f:return {r['case_id']:r for r in csv.DictReader(f)}
def reviews(text):
    return set(re.findall(r'^\| (\S+) \| NEEDS_REVIEW \|',text,re.M))

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('prior',type=Path,help='Directory containing the previous output.csv and code.zip')
    args=cli.parse_args()
    before=load(args.prior/'output.csv')
    with zipfile.ZipFile(args.prior/'code.zip') as z:
        queue=reviews(z.read('evaluation/evaluation.md').decode())
    after=load(ROOT/'output.csv')
    traces={r['case_id']:r for r in map(json.loads,(CODE/'traces.jsonl').open())}
    assert before.keys()==after.keys()==traces.keys()
    delta=[];report=[]
    for k,row in after.items():
        t=traces[k]
        comps=[a for a in json.loads(row['comparisons_json']) if a['status']=='analyzed']
        logs=[v for v in t['creative_review'] if v['condition']]
        by_pair={(a,s) for a,s,v in alloc(row)}
        changes=alloc(row)!=alloc(before[k])
        observations=[]
        for v in logs:
            result=v['verdict']
            if result:
                label='cleared' if result['passes'] else 'excluded'
                observations.append(f"{v['ad_id']} {label} at {result['frame']}: {result['evidence']}")
            else:observations.append(v['ad_id']+' lacks verified media evidence')
            if (v['ad_id'],v['scope']) in by_pair:
                assert result and result['passes'] and result['frame'] in (list(v['ocr']) or ['copy'])
        notes=[]
        for c in comps:
            finding=', '.join(c['risks']) or 'No recorded assignment or settlement alert. No individual causal credit assumed.'
            if c.get('assignment_caution'):finding+=' '+c['assignment_caution']['quote']
            notes.append(c['comparison_id']+' '+finding)
        if changes:
            delta.append([k,format_plan(before[k]),format_plan(row),row['unallocated_budget_usd'],' '.join(observations),row['rationale']])
        if k in queue:
            report.append([k,'changed' if changes else 'unchanged',format_plan(row),' '.join(observations) or 'No visual gate',' '.join(notes) or 'No recorded comparison',row['rationale']])
    for name,header,rows in [('allocation_changes',['case_id','before','after','remaining_usd','media_evidence','reason'],delta),('review_cases',['case_id','change','allocation','creative_review','assignment_review','decision'],report)]:
        with (CODE/'evaluation'/(name+'.csv')).open('w',encoding='utf-8',newline='') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(header);w.writerows(rows)
    print(len(report),'reviewed,',len(delta),'changed of',len(after))
if __name__=='__main__':main()
