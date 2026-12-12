"""Two AI calls for course understanding + mock. Source roles remain explicit."""
import hashlib
import json
import re
from collections import Counter
from datetime import date
from typing import Literal
from pydantic import BaseModel,Field
from .models import CourseTopic,Kind,MockExam
from .materials import retrieve_chunks
from .llm import LLMError

class TypeMix(BaseModel):
    theory:int=Field(ge=0,le=60)
    technical:int=Field(ge=0,le=60)
    numerical:int=Field(ge=0,le=60)
    multiple_choice:int=Field(ge=0,le=60)
    other:int=Field(ge=0,le=60)

class QuestionLabel(BaseModel):
    id:str
    topics:list[str]
    kind:Kind
    family:str

class InferredFormat(BaseModel):
    question_count:int=Field(ge=1,le=60)
    mix:TypeMix
    difficulty:Literal['easy','medium','hard']
    duration_minutes:int=Field(ge=10,le=300)
    duration_basis:Literal['observed','estimated']
    duration_evidence:str
    duration_source_id:str
    explanation:str

class Understanding(BaseModel):
    summary:str
    language:Literal['English','Italiano']
    topics:list[CourseTopic]
    labels:list[QuestionLabel]
    format:InferredFormat
    limitations:list[str]

class AutomaticResult(BaseModel):
    fingerprint:str
    model:str
    understanding:Understanding
    mock:MockExam|None=None
    generation_error:str=''
    source_mode:Literal['materials_only','exams_only','both']
    sample_notes:list[str]

def fingerprint(exams,materials):
    value={'exams':sorted([{'id':e.id,'date':e.date,'session':e.session,'questions':[(q.id,q.text,q.solution,q.topics,q.kind) for q in e.questions]} for e in exams],key=lambda e:e['id']),
           'materials':sorted([(m.id,hashlib.sha256(json.dumps({'pages':m.pages,'chunks':[(c.id,c.text) for c in m.chunks]},sort_keys=True).encode()).hexdigest()) for m in materials])}
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()

def evidence(exams,materials):
    entries=[];notes=[]
    # Balanced excerpts from all papers; full question counts stay available even when sampled.
    per_paper=max(1500,min(18000,110000//max(1,len(exams))))
    for e in sorted(exams,key=lambda e:(e.date or '',e.id),reverse=True)[:40]:
        questions=e.questions
        if len(questions)>60: notes.append(f'{e.filename}: only the first 60 question blocks are sampled; the full format may not be represented.')
        allowance=max(80,per_paper//max(1,len(questions)))
        for q in questions[:60]:
            excerpt=q.text[:allowance]
            entries.append({'id':q.id,'role':'exam_question','file':e.filename,'exam_id':e.id,'date':e.date,'page':q.page_start,'text':excerpt,'source_warning':q.review_notes})
            if len(excerpt)<len(q.text): notes.append(f'{e.filename}, Q{q.number}: excerpt used.')
        # Headers/raw passages supply timing evidence and support unsupported question layouts.
        budget=2500 if questions else per_paper
        for page,text in enumerate(e.pages,1):
            if budget<=0: break
            part=text[:min(1500,budget)];budget-=len(part)
            if part.strip(): entries.append({'id':f'e:{e.id[:12]}:p{page}','role':'exam_page','exam_id':e.id,'date':e.date,'file':e.filename,'page':page,'text':part})
    if len(exams)>40: notes.append('Only the 40 most recent dated past papers were sampled for AI analysis; all imported papers remain stored.')
    teaching=retrieve_chunks(materials,[],limit=24,budget=35000)
    entries += [dict(c,role='teaching',file=c['filename']) for c in teaching]
    if materials: notes.append('Teaching material: up to 24 excerpts / 35,000 characters. This is a sample, not complete coverage.')
    return entries,list(dict.fromkeys(notes))

def expected_count(exams):
    # Modal recognized count; ties favor the latest dated paper, rather than an arbitrary number.
    available=[e for e in exams if 1<=len(e.questions)<=60]
    if not available: return None
    counts=Counter(len(e.questions) for e in available)
    best=max(counts.values())
    return len(max((e for e in available if counts[len(e.questions)]==best),key=lambda e:(e.date or '',e.id)).questions)

def analyze_course(service,exams,materials,course):
    exams=[e for e in exams if e.course==course]
    materials=[m for m in materials if m.course==course]
    if not exams and not materials: raise LLMError('Upload course material or past exams first.')
    for exam in exams:
        if not exam.questions and any(p.strip() for p in exam.pages):
            extracted=service.analyze(exam,[])
            exam.questions=extracted.questions;exam.method=extracted.method
    entries,notes=evidence(exams,materials)
    if not entries: raise LLMError('No readable text found. These documents need OCR before AI analysis.')
    target=expected_count(exams)
    report=service._parse(Understanding,
        'Understand this course automatically. Teaching material defines content; past exams define question counts, type mix, style and difficulty. Use a coherent shared topic taxonomy and label EVERY supplied exam_question exactly once with topic names from your taxonomy and a short recurring question FAMILY (e.g. recurrence solving, not literal numeric data). Never treat teaching exercises as past exam observations. Topics need valid evidence IDs. Infer a practice format; if recognized_question_count is supplied you MUST use that question_count, with type mix summing to it. Otherwise infer from exam pages, or choose a reasonable estimated practice format when only materials exist. Duration must be labelled estimated unless an explicit duration is quoted verbatim from an exam_page; supply its source ID and exact quote for observed duration, empty strings for estimated. Do not invent a date, session or probability of future questions. No historical predictions are possible from teaching material alone. Choose source language for output; explain uncertainty, sampling and layout losses.',
        {'course':course,'recognized_question_count':target,'papers':[{'id':e.id,'file':e.filename,'date':e.date,'recognized_questions':len(e.questions)} for e in exams],
         'source_mode':'both' if exams and materials else 'exams_only' if exams else 'materials_only','evidence':entries})
    allowed={item['id']:item for item in entries}
    question_ids={item['id'] for item in entries if item['role']=='exam_question'}
    if {l.id for l in report.labels}!=question_ids or len(report.labels)!=len(question_ids): raise LLMError('AI question labels do not match the sampled exam questions. Retry analysis.')
    topic_names={t.name for t in report.topics}
    if not topic_names or len(topic_names)!=len(report.topics): raise LLMError('AI returned missing or duplicate topics.')
    if any(not t.source_ids or not set(t.source_ids)<=allowed.keys() for t in report.topics): raise LLMError('AI topic references are invalid.')
    if any(not l.topics or not set(l.topics)<=topic_names for l in report.labels): raise LLMError('AI topic labels are inconsistent.')
    fmt=report.format
    if sum(fmt.mix.model_dump().values())!=fmt.question_count or (target and fmt.question_count!=target): raise LLMError('AI exam structure does not match the source question counts.')
    if fmt.duration_basis=='observed':
        source=allowed.get(fmt.duration_source_id)
        if not source or source['role']!='exam_page' or not fmt.duration_evidence.strip() or fmt.duration_evidence not in source['text']:
            raise LLMError('AI duration has no valid source quotation.')
        measures=[float(n.replace(',','.'))*(60 if u.lower() in {'hours','hour','ore','ora','h'} else 1) for n,u in re.findall(r'(\d+(?:[.,]\d+)?)\s*(minutes?|minuti|mins?|hours?|ore|ora|h)\b',fmt.duration_evidence,re.I)]
        if not measures or not (fmt.duration_minutes in measures or fmt.duration_minutes==sum(measures)):
            raise LLMError('AI duration does not match the quoted time.')
    # Assign only validated classifications. Unsampled questions remain explicitly outside AI coverage.
    labels={label.id:label for label in report.labels}
    for e in exams:
        for q in e.questions:
            if q.id in labels:
                q.topics=labels[q.id].topics;q.kind=labels[q.id].kind
    return AutomaticResult(fingerprint=fingerprint(exams,materials),model=service.model,understanding=report,
                           source_mode='both' if exams and materials else 'exams_only' if exams else 'materials_only',sample_notes=notes)

def generate_automatic(service,result,exams,materials,course,target_context=None):
    exams=[e for e in exams if e.course==course]
    materials=[m for m in materials if m.course==course]
    if result.fingerprint!=fingerprint(exams,materials): raise LLMError('The course changed. Analyze it again before generating another mock.')
    entries,_=evidence(exams,materials)
    allowed={e['id']:e for e in entries}
    teaching={k for k,v in allowed.items() if v['role']=='teaching'}
    past={k for k,v in allowed.items() if v['role'].startswith('exam_')}
    fmt=result.understanding.format
    mock=service._parse(MockExam,
        'Use target_calendar_evidence, when supplied, only to guide practice emphasis while retaining broad course coverage; never describe practice topics as predicted future questions. Write a NEW realistic, self-contained mock exam automatically using the inferred format exactly: count, type mix, difficulty, duration and language. All data, numerical values, graph edge lists, diagrams described textually and code required to solve a question must be included in the question itself. Provide worked solutions. Do not copy malformed source questions or rely on missing figures. Teaching sources define course content; past exams define style. Every question must cite valid evidence IDs, including at least one teaching source if teaching exists and at least one exam source if past exams exist. Use only topic names in the understanding. With materials only, this is an estimated practice format, not a historical exam prediction. Never claim to forecast exact future exam questions.',
        {'course':course,'understanding':result.understanding.model_dump(),'target_calendar_evidence':target_context,'evidence':entries})
    if len(mock.questions)!=fmt.question_count or Counter(q.kind for q in mock.questions)!=Counter({k:v for k,v in fmt.mix.model_dump().items() if v}): raise LLMError('Generated exam does not match the automatically inferred structure.')
    topics={t.name for t in result.understanding.topics}
    if mock.duration_minutes!=fmt.duration_minutes or any(q.difficulty!=fmt.difficulty or q.topic not in topics for q in mock.questions): raise LLMError('Generated exam does not match its inferred settings.')
    for q in mock.questions:
        refs=set(q.source_ids)
        if not refs or not refs<=allowed.keys() or (teaching and not refs&teaching) or (past and not refs&past): raise LLMError('Generated exam is missing valid course/exam evidence.')
    return mock

class TimelineNarrative(BaseModel):
    summary:str
    observations:list[str]
    limitations:list[str]

def explain_timeline(service,result,calendar,families,trials):
    if result.source_mode=='materials_only': return None
    return service._parse(TimelineNarrative,
        'Explain only the supplied computed historical evidence for the target exam CALL. Compare same-call patterns, preceding partner call conditions, question families and alternating-year evidence; do not invent observations when counts are small. No topic probabilities, exact question forecasts or claims of significance. Explicitly state insufficient evidence and unknown missing calls. If timeline recall does not beat baseline, say so. Interpret the supplied numbers; do not invent additional calculations or change them. Write in the course language.',
        {'language':result.understanding.language,'calendar_evidence':calendar,'question_families':families,'backtest':trials})
