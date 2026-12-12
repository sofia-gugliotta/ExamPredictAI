"""Call-aware descriptive evidence. Missing calls are unknown, never zero observations."""
from collections import Counter
from datetime import date
from .patterns import alternating_score

CALLS={1:'January',2:'February',6:'June',7:'July',9:'September'}
SESSIONS={1:'Winter',2:'Winter',6:'Summer',7:'Summer',9:'September'}
PREVIOUS={2:1,7:6}

def next_call(today):
    month=next((m for m in CALLS if m>today.month),None)
    return (today.year,month) if month else (today.year+1,1)

def parse_date(value):
    try: return date.fromisoformat(value) if value else None
    except (ValueError,TypeError): return None

def bins_for(exams,year,month,as_of=None):
    cutoff=date(year,month,1)
    bins={};excluded=[]
    for e in exams:
        day=parse_date(e.date)
        if day is None or day.month not in CALLS or not any(t!='Unclassified' for q in e.questions for t in q.topics):
            excluded.append(e.filename);continue
        if day>=cutoff or (as_of and day>as_of): continue
        b=bins.setdefault((day.year,day.month),{'year':day.year,'month':day.month,'topics':set(),'files':[]})
        b['topics'].update(t for q in e.questions for t in q.topics if t!='Unclassified')
        b['files'].append(e.filename)
    return bins,excluded

def call_insights(exams,year,month,as_of=None):
    if month not in CALLS: raise ValueError('Choose January, February, June, July or September.')
    bins,excluded=bins_for(exams,year,month,as_of)
    ordered=sorted(bins)
    topics=sorted({t for b in bins.values() for t in b['topics']})
    same=sorted(k for k in bins if k[1]==month)
    rows=[]
    for topic in topics:
        global_rate=sum(topic in b['topics'] for b in bins.values())/len(bins)
        same_hits=sum(topic in bins[k]['topics'] for k in same)
        same_rate=same_hits/len(same) if same else None
        recent=sum(topic in bins[k]['topics'] for k in ordered[-3:])/min(3,len(ordered))
        score=.9*global_rate+.1*recent
        if len(same)>=3: score=.55*global_rate+.35*same_rate+.1*recent
        alt=None
        years=[k[0] for k in same]
        if len(years)>=6 and max(years)-min(years)+1==len(years):
            alt=alternating_score([int(topic in bins[k]['topics']) for k in same])
        if alt and years[-1]==year-1:
            score=.8*score+.2*(topic not in bins[same[-1]]['topics'])
        conditional=None;pairs=[];current_previous=None
        previous=PREVIOUS.get(month)
        if previous and (year,previous) in bins:
            current_previous=topic in bins[(year,previous)]['topics']
            pairs=[(topic in bins[(y,previous)]['topics'],topic in bins[(y,month)]['topics'])
                   for y,m in same if (y,previous) in bins]
            matched=[outcome for state,outcome in pairs if state==current_previous]
            if matched:
                conditional=sum(matched)/len(matched)
                if len(matched)>=3: score=.75*score+.25*conditional
        else: matched=[]
        rows.append({'Topic':topic,'All observed calls':len(bins),'Overall frequency %':round(100*global_rate,1),
                     'Same-call years':len(same),'Same-call occurrences':same_hits,
                     'Same-call frequency %':round(100*same_rate,1) if same_rate is not None else None,
                     'Alternating years':bool(alt),'Alternation agreement %':round(100*alt,1) if alt else None,
                     'Previous partner call available':current_previous is not None,
                     'Topic in preceding partner call':current_previous,
                     'Matching historical pairs':len(matched),
                     'Conditional frequency %':round(100*conditional,1) if conditional is not None else None,
                     'Experimental priority':round(100*score,1),
                     'Evidence strength':'Limited' if len(same)<3 else 'Descriptive only'})
    coverage=[{'Year':y,**{CALLS[m]:('Uploaded' if (y,m) in bins else 'Unknown / not uploaded') for m in CALLS}} for y in sorted({k[0] for k in bins})]
    return {'target':f'{CALLS[month]} {year}','rows':sorted(rows,key=lambda r:(-r['Experimental priority'],r['Topic'])),
            'coverage':coverage,'excluded':excluded,'observed_calls':len(bins),'same_call_years':len(same),
            'warnings':['Files in the same year/call are grouped; they may be parallel versions or extra dates outside this calendar.',
                        'A missing paper is unknown, not evidence that a topic was absent.',
                        'No calibrated prediction probabilities are provided. Labels are AI-inferred and may contain errors.']}

def call_backtest(exams,k=3,as_of=None):
    candidates=sorted({(d.year,d.month) for e in exams if (d:=parse_date(e.date)) and d.month in CALLS and (not as_of or d<=as_of)})
    trials=[]
    for year,month in candidates:
        bins,_=bins_for(exams,year,month,as_of)
        if len(bins)<4: continue
        result=call_insights(exams,year,month,as_of)
        predicted=[r['Topic'] for r in result['rows'][:k]]
        baseline=sorted({t for b in bins.values() for t in b['topics']},key=lambda t:(-sum(t in b['topics'] for b in bins.values()),t))[:k]
        actual={t for e in exams if (d:=parse_date(e.date)) and (d.year,d.month)==(year,month) and (not as_of or d<=as_of) for q in e.questions for t in q.topics if t!='Unclassified'}
        if not actual: continue
        trials.append({'Held-out call':f'{CALLS[month]} {year}','Earlier observed calls':len(bins),
                       'Frequency recall':len(set(baseline)&actual)/len(actual),'Timeline recall':len(set(predicted)&actual)/len(actual)})
    return trials
