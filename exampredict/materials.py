"""Course-independent local text indexing and page-grounded topic matching."""
import re
from collections import Counter
from .models import Material, MaterialChunk, CourseTopic
from .extraction import extract_pdf
from .analysis import STOP

STOPWORDS = STOP | set('have has will can when which where then than their your you our some only also through below above between there these those what how why use used using not per con che del della delle degli dei una uno sono alla alle nel nella gli sul come questo questa anche nella dello essere deve ogni oppure dopo prima more such consider assume respectively following indicate integers sequence entire size equal single separated standard libraries receives parameters must include stored elements content output input final values report example format following please integer function array program'.split())

def terms(text):
    return [w for w in re.findall(r'[^\W\d_]{4,}', text.lower()) if w not in STOPWORDS]

def extract_material(data, filename, course, category='slides'):
    raw = extract_pdf(data, filename, course)
    chunks=[]
    for page, text in enumerate(raw.pages,1):
        for start in range(0,len(text),2500):
            part=text[start:start+2500].strip()
            if part:
                chunks.append(MaterialChunk(id=f'm:{raw.id[:12]}:p{page}:{start//2500}',page=page,text=part))
    return Material(id=raw.id,filename=filename,course=raw.course,category=category,pages=raw.pages,chunks=chunks,
                    warnings=[w for w in raw.warnings if not w.startswith('No supported question')])

def propose_topics(materials, exams, limit=18):
    # Document frequency across pages/questions, not counts dominated by long solutions.
    frequency=Counter()
    for m in materials:
        for page in m.pages:
            frequency.update(set(terms(page)))
    for e in exams:
        for q in e.questions:
            frequency.update(set(terms(q.text)))
    return [CourseTopic(name=t.capitalize(),keywords=[t]) for t,_ in frequency.most_common(limit)]

def match_topics(text, catalog):
    lower=text.lower()
    scored=[]
    for topic in catalog:
        keys=set([topic.name.lower()]+[k.lower() for k in topic.keywords if k.strip()])
        score=sum(len(re.findall(r'(?<!\w)'+re.escape(k)+r'(?!\w)',lower)) for k in keys)
        if score:
            scored.append((score,topic.name))
    return [t for _,t in sorted(scored,key=lambda x:(-x[0],x[1]))[:3]]

def apply_catalog(exams, materials, catalog):
    for exam in exams:
        for q in exam.questions:
            q.topics=match_topics(q.text,catalog) or ['Unclassified']
    for material in materials:
        for chunk in material.chunks:
            chunk.topics=match_topics(chunk.text,catalog)

def coverage(exams, materials, catalog):
    rows=[]
    for topic in catalog:
        qs=[(e,q) for e in exams for q in e.questions if topic.name in q.topics]
        chunks=[(m,c) for m in materials for c in m.chunks if topic.name in c.topics]
        pages={(m.id,c.page) for m,c in chunks}
        rows.append({'Argomento':topic.name,'Pagine didattiche':len(pages),'Esami':len({e.id for e,q in qs}),
                     'Domande':len(qs),'Stato':'Materiale + esami' if pages and qs else 'Solo materiale' if pages else 'Solo esami' if qs else 'Nessun riscontro'})
    return rows

def retrieve_chunks(materials, topics, limit=16, budget=22000):
    candidates=[]
    for m in materials:
        for c in m.chunks:
            score=len(set(topics)&set(c.topics)) if topics else (1 if c.topics else 0)
            if topics and not score:
                continue
            candidates.append((score,m,c))
    # Round-robin documents prevents the first slide deck monopolizing context.
    candidates.sort(key=lambda x:(-x[0],x[2].page,x[1].id))
    chosen=[];used=0;counts=Counter()
    while candidates and len(chosen)<limit:
        candidates.sort(key=lambda x:(counts[x[1].id],-x[0],x[2].page))
        _,m,c=candidates.pop(0)
        if used+len(c.text)>budget:
            continue
        chosen.append({'id':c.id,'filename':m.filename,'page':c.page,'topics':c.topics,'text':c.text})
        used+=len(c.text);counts[m.id]+=1
    return chosen
