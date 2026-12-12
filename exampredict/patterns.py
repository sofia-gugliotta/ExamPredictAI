"""Descriptive chronology and expanding-window comparison, never calibrated probabilities."""
from collections import Counter
from datetime import date

def dated_sittings(exams, session=''):
    # Group same-date papers; alternate versions are not independent chronological sittings.
    groups={}
    for e in exams:
        if not e.date or (session and e.session.strip().casefold()!=session.strip().casefold()):
            continue
        try:
            day=date.fromisoformat(e.date)
        except ValueError:
            continue
        key=day.isoformat()
        group=groups.setdefault(key,{'date':key,'topics':set(),'files':[], 'sessions':set()})
        group['topics'].update(t for q in e.questions for t in q.topics if t!='Unclassified')
        group['files'].append(e.filename)
        if e.session: group['sessions'].add(e.session)
    return [groups[k] for k in sorted(groups)]

def alternating_score(bits):
    n=len(bits)
    if n<6: return None
    agreement=max(sum(v==i%2 for i,v in enumerate(bits)),sum(v!=i%2 for i,v in enumerate(bits)))/n
    majority=max(sum(bits),n-sum(bits))/n
    return agreement if agreement>=.8 and agreement-majority>=.15 else None

def rank_topics(sittings, topics):
    rows=[]
    for topic in topics:
        bits=[int(topic in s['topics']) for s in sittings]
        n=len(bits)
        if not n: continue
        freq=sum(bits)/n
        recent=sum(bits[-3:])/min(3,n)
        alt=alternating_score(bits)
        # Experimental priority index; gap alone deliberately doesn't boost likelihood.
        score=.75*freq+.25*recent
        if alt is not None:
            score=.7*score+.3*(1-bits[-1])
        gap=next((i for i,v in enumerate(reversed(bits)) if v),n)
        rows.append({'Argomento':topic,'Presenze':sum(bits),'Appelli osservati':n,
                     'Frequenza storica %':round(freq*100,1),'Appelli caricati senza presenza':gap,
                     'Alternanza osservata':f'{alt*100:.0f}% di corrispondenza' if alt else 'Non rilevata / dati insufficienti',
                     'Indice sperimentale':round(score*100,1),'Ultima presenza':next((s['date'] for s in reversed(sittings) if topic in s['topics']),'Mai')})
    return sorted(rows,key=lambda r:(-r['Indice sperimentale'],r['Argomento']))

def chronology_rows(sittings, topics):
    return [{'Data':s['date'],**{t:int(t in s['topics']) for t in topics}} for s in sittings]

def yearly_alternation(sittings, topics):
    if not sittings: return []
    years={int(s['date'][:4]) for s in sittings}
    # A year with no uploaded paper is missing, never a topic absence.
    if len(years)<6 or max(years)-min(years)+1!=len(years): return []
    rows=[]
    for topic in topics:
        bits=[int(any(topic in s['topics'] for s in sittings if int(s['date'][:4])==y)) for y in sorted(years)]
        score=alternating_score(bits)
        if score:
            rows.append({'Argomento':topic,'Anni osservati':len(years),'Corrispondenza alternanza %':round(score*100,1)})
    return rows

def backtest(sittings, k=3, min_train=4):
    """Past-only topic vocabulary/rankings; later papers never alter training features."""
    trials=[]
    for i in range(min_train,len(sittings)):
        train=sittings[:i]
        vocabulary=sorted({t for s in train for t in s['topics']})
        if not vocabulary: continue
        ranked=rank_topics(train,vocabulary)
        experimental=[r['Argomento'] for r in ranked[:k]]
        baseline=sorted(vocabulary,key=lambda t:(-sum(t in s['topics'] for s in train),t))[:k]
        actual=sittings[i]['topics']
        if not actual: continue
        trials.append({'Data test':sittings[i]['date'],'Appelli precedenti':i,
                       'Recall frequenza':len(set(baseline)&actual)/len(actual),
                       'Recall indice':len(set(experimental)&actual)/len(actual),
                       'Argomenti reali':', '.join(sorted(actual)),
                       'Scelta frequenza':', '.join(baseline),'Scelta indice':', '.join(experimental)})
    if not trials:
        return {'trials':[], 'baseline_recall':None,'experimental_recall':None,'conclusion':'Dati insufficienti: servono almeno 5 date distinte con argomenti.'}
    baseline=sum(t['Recall frequenza'] for t in trials)/len(trials)
    experiment=sum(t['Recall indice'] for t in trials)/len(trials)
    return {'trials':trials,'baseline_recall':baseline,'experimental_recall':experiment,
            'conclusion':('Su questo campione l’indice supera la sola frequenza. Non dimostra affidabilità futura.' if experiment>baseline else 'Su questo campione l’indice non migliora la sola frequenza: non emerge un vantaggio predittivo.')}
