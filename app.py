"""Upload → automatic understanding → exam outlook and ready-to-use practice."""
import hashlib
import json
import os
import re
import runpy
from datetime import date,datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from exampredict.models import Exam,Material
from exampredict.config import configured_model
from exampredict.storage import WorkspaceStore
from exampredict.extraction import extract_pdf
from exampredict.materials import extract_material
from exampredict.review import triage
from exampredict.analysis import local_analysis
from exampredict.llm import LLMService
from exampredict.automatic import AutomaticResult,analyze_course,generate_automatic,fingerprint,explain_timeline,TimelineNarrative
from exampredict.calendar_patterns import CALLS,SESSIONS,next_call,call_insights,call_backtest
from exampredict.export import markdown,printable_html

ROOT=Path(__file__).parent
LOCAL=Path(os.getenv('EXAMPREDICT_DATA_DIR',str(ROOT/'local')))
load_dotenv(ROOT/'.env')
st.set_page_config(page_title='ExamPredict',page_icon='📚',layout='wide')
if st.sidebar.toggle('Advanced tools',key='advanced_mode'):
    runpy.run_path(str(ROOT/'advanced_app.py'),run_name='__main__')
    st.stop()
try:
    store=WorkspaceStore(LOCAL/'workspace.sqlite3')
    if 'workspace_v2' not in st.session_state:
        es,ms,cs=store.load()
        st.session_state.exams=es;st.session_state.materials=ms;st.session_state.catalogs=cs;st.session_state.workspace_v2=True
except Exception:
    st.error('Your local workspace could not be opened. Keep a copy of the local folder before attempting recovery.');st.stop()

def save(): store.save(st.session_state.exams,st.session_state.materials,st.session_state.catalogs)

known=sorted({e.course for e in st.session_state.exams}|{m.course for m in st.session_state.materials}|set(st.session_state.catalogs)) or ['My course']
if st.session_state.get('simple_next_course') in known:
    st.session_state.simple_course=st.session_state.pop('simple_next_course')
with st.sidebar:
    selected=st.selectbox('Course',known+['＋ New course'],key='simple_course')
    course=(st.text_input('New course name') if selected=='＋ New course' else selected).strip()
    with st.expander('AI connection',expanded=not bool(os.getenv('OPENAI_API_KEY'))):
        key=st.text_input('OpenAI API key',value=os.getenv('OPENAI_API_KEY',''),type='password')
        model=st.text_input('Model',value=configured_model(os.getenv('OPENAI_MODEL')))
        st.caption('Set up once per browser session, or use .env. Keys are never included in your saved course.')
    st.caption('Your documents and results are saved on this Mac. Advanced tools contain source correction, metadata editing, backups and optional manual controls.')
if not course: st.info('Give the course a name to start.');st.stop()
exams=[e for e in st.session_state.exams if e.course==course]
materials=[m for m in st.session_state.materials if m.course==course]

TODAY=datetime.now(ZoneInfo('Europe/Rome')).date()
default_year,default_month=next_call(TODAY)
with st.sidebar.expander('Next exam · optional'):
    month=st.selectbox('Target call',list(CALLS),index=list(CALLS).index(default_month),format_func=lambda m:CALLS[m])
    year=st.number_input('Target year',2000,2100,default_year)
    st.caption('Default calendar: January + February (winter), June + July (summer), September. Change the target if your next exam is different. Other calendars can be analysed in Advanced tools.')

st.title('📚 ExamPredict')
st.write('Upload your course. Get an exam outlook and a mock exam that fits it.')
st.caption(f'{course} · Next exam: {CALLS[month]} {year} · {len(materials)} saved materials · {len(exams)} saved past papers')
left,right=st.columns(2)
with left:
    st.subheader('Course materials')
    teaching=st.file_uploader('Slides, notes and handouts · optional',type=['pdf'],accept_multiple_files=True,key='simple_materials')
with right:
    st.subheader('Past exams')
    papers=st.file_uploader('Past papers, with or without solutions · optional',type=['pdf'],accept_multiple_files=True,key='simple_exams')
st.caption('Upload either collection or both. PDF text only, up to 25 MB / 150 pages each. Clicking Analyze sends selected text to OpenAI and may incur API charges. AI analyses a bounded sample; unreadable scans need OCR.')

# No format settings, type counts, topic editing or mandatory review in the main flow.
start=st.button('Analyze my course',type='primary',disabled=not (teaching or papers or exams or materials))

def inferred_date(exam):
    if exam.date: return
    text='\n'.join(exam.pages[:2])
    match=re.search(r'\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b',text)
    if match:
        try: exam.date=date(int(match[3]),int(match[2]),int(match[1])).isoformat()
        except ValueError: pass

def upload_all():
    errors=[]
    for role,files in [('material',teaching),('exam',papers)]:
        for f in files:
            try:
                data=f.getvalue()
                doc=extract_material(data,f.name,course) if role=='material' else triage(local_analysis(extract_pdf(data,f.name,course)))
                if role=='exam': inferred_date(doc)
                target=st.session_state.materials if role=='material' else st.session_state.exams
                if not any(d.id==doc.id and d.course==course for d in target): target.append(doc)
                identity=hashlib.sha256((course+'\0'+doc.id).encode()).hexdigest()
                path=LOCAL/'pdfs'/f'{identity}.pdf';path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
            except (ValueError,OSError) as exc: errors.append(f'{f.name}: {exc}')
    save()
    st.session_state.simple_next_course=course
    return errors

def course_docs():
    return ([e for e in st.session_state.exams if e.course==course],[m for m in st.session_state.materials if m.course==course])

def timeline(result,es):
    labels={l.id:l for l in result.understanding.labels}
    # Do not mix unsampled lexical hints with validated shared AI topic categories.
    labelled=[e.model_copy(deep=True) for e in es if e.questions and all(q.id in labels for q in e.questions)]
    for e in labelled:
        for q in e.questions: q.topics=labels[q.id].topics
    calendar=call_insights(labelled,year,month,TODAY)
    families={l.id:l.family for l in result.understanding.labels if l.family.strip()}
    copies=[e.model_copy(deep=True) for e in labelled]
    for e in copies:
        for q in e.questions: q.topics=[families[q.id]] if q.id in families else []
    family=call_insights(copies,year,month,TODAY)
    trials=call_backtest(labelled,3,TODAY)
    return calendar,family,trials

try:
    cached=store.load_analysis(course)
    result=AutomaticResult.model_validate(cached['result']) if cached else None
except (ValueError,KeyError,TypeError):
    result=None;cached=None
if result and result.fingerprint!=fingerprint(exams,materials):
    result=None;cached=None

if start:
    errors=upload_all()
    for error in errors: st.error(error)
    exams,materials=course_docs()
    # Recheck fingerprint after uploads; keep an earlier report when only generation needs retrying.
    if result and result.fingerprint!=fingerprint(exams,materials): result=None;cached=None
    try:
        service=LLMService(key,model)
        with st.status('Understanding your course…',expanded=True) as status:
            if result is None or result.model!=model:
                st.write('Reading a sample of the two collections and inferring the exam structure…')
                result=analyze_course(service,exams,materials,course)
                st.session_state.catalogs[course]=result.understanding.topics
                save()
                cached={'result':result.model_dump(),'timeline':None,'target':None}
                store.save_analysis(course,cached)
            if result.source_mode!='materials_only' and (not cached.get('timeline') or cached.get('target')!=[year,month]):
                st.write(f'Comparing {CALLS[month]} papers across years, partner calls and recurring question families…')
                calendar,family,trials=timeline(result,exams)
                narrative=explain_timeline(service,result,calendar,family,trials)
                cached['timeline']=narrative.model_dump() if narrative else None;cached['target']=[year,month]
                store.save_analysis(course,cached)
            if result.mock is None or (exams and cached.get('mock_target')!=[year,month]):
                st.write('Creating a self-contained mock exam using the inferred format…')
                try:
                    result.mock=generate_automatic(service,result,exams,materials,course,target_context=timeline(result,exams)[0] if exams else None);result.generation_error='';cached['mock_target']=[year,month]
                except ValueError as exc:
                    result.generation_error=str(exc)
                cached['result']=result.model_dump();store.save_analysis(course,cached)
            status.update(label='Your course is ready',state='complete',expanded=False)
    except ValueError as exc: st.error(str(exc))
    except OSError: st.error('The local result could not be saved. Check disk space and folder permissions.')

if result:
    report=result.understanding;fmt=report.format
    st.subheader('Your course, understood')
    st.write(report.summary)
    a,b,c=st.columns(3)
    a.metric('Questions per mock',fmt.question_count)
    b.metric('Suggested duration',f'{fmt.duration_minutes} min')
    c.metric('Format based on','Course materials' if result.source_mode=='materials_only' else 'Past exams')
    st.caption(f'Duration: {fmt.duration_basis}. {fmt.explanation}')
    if fmt.duration_basis=='observed': st.caption('Timing evidence: '+fmt.duration_evidence)
    if result.source_mode=='materials_only':
        st.warning('Materials-only practice: the format is estimated. No historical exam predictions can be made without past exams.')
    else:
        st.subheader(f'Exam outlook · {CALLS[month]} {year}')
        calendar,family,trials=timeline(result,exams)
        st.caption(f"Based on {calendar['observed_calls']} observed year/call combinations, including {calendar['same_call_years']} previous {CALLS[month]} calls. Only fully AI-labelled sampled papers enter this timeline. Missing calls are unknown, not topic absences.")
        if cached and cached.get('timeline') and cached.get('target')==[year,month]:
            narrative=TimelineNarrative.model_validate(cached['timeline'])
            st.write(narrative.summary)
            for observation in narrative.observations: st.write('• '+observation)
        else: st.info('Target changed. The evidence below updates locally; click Analyze to refresh the AI interpretation for this call.')
        if calendar['rows']:
            st.dataframe(pd.DataFrame(calendar['rows'])[['Topic','Same-call years','Same-call frequency %','Alternating years','Matching historical pairs','Experimental priority']].head(6),hide_index=True)
        else: st.info('There are no dated, classified past papers before this call. Add dated exams or correct dates in Advanced tools.')
        st.caption('Priority is an experimental index, NOT a probability. It combines general frequency, same-call evidence, recent papers and supported alternation/partner-call patterns. An overdue topic is not automatically more likely.')
        if trials:
            baseline=sum(t['Frequency recall'] for t in trials)/len(trials);seasonal=sum(t['Timeline recall'] for t in trials)/len(trials)
            st.write(f'Historical check, top 3 topics: frequency recall {baseline:.0%}; timeline recall {seasonal:.0%} ({len(trials)} held-out calls).')
            if seasonal<=baseline: st.info('The timeline index does not outperform simple frequency on this sample.')
        else: st.caption('Too few earlier calls for a historical comparison.')
        with st.expander('See timeline evidence and recurring question families'):
            if calendar['coverage']: st.dataframe(pd.DataFrame(calendar['coverage']),hide_index=True)
            if family['rows']: st.dataframe(pd.DataFrame(family['rows']),hide_index=True)
            if trials: st.dataframe(pd.DataFrame(trials),hide_index=True)
            if calendar['excluded']: st.warning('Dates/topics missing or outside this calendar: '+', '.join(calendar['excluded']))
            st.caption('Question families are AI-inferred semantic categories, not proof of identical repeated questions. Only preceding calls enter each historical score; the shared topic taxonomy is inferred from the full uploaded sample, so this is exploratory, not independent validation.')
    st.subheader('Your mock exam')
    if result.generation_error: st.warning('The course analysis is saved, but generation needs retrying: '+result.generation_error)
    if st.button('Create another mock' if result.mock else 'Retry mock generation'):
        try:
            with st.spinner('Creating a new paper using the inferred structure…'):
                mock=generate_automatic(LLMService(key,model),result,exams,materials,course,target_context=timeline(result,exams)[0] if exams else None)
            result.mock=mock;result.generation_error='';cached=cached or {};cached['mock_target']=[year,month];cached['result']=result.model_dump();store.save_analysis(course,cached);st.rerun()
        except ValueError as exc: st.error(str(exc))
    if result.mock:
        if exams and cached and cached.get('mock_target')!=[year,month]: st.caption('This saved mock used a different target call. Analyze again or create another mock to use the new target.')
        show=st.toggle('Show worked solutions',value=False)
        with st.expander('Open your mock exam'):
            st.markdown(markdown(result.mock,show))
        st.download_button('Download mock exam',markdown(result.mock,show),'mock_exam.md','text/markdown')
        st.download_button('Printable version',printable_html(result.mock,show),'mock_exam.html','text/html')
    with st.expander('Sources, inferred format and limitations'):
        st.write({k:v for k,v in fmt.mix.model_dump().items() if v})
        st.write([t.name for t in report.topics])
        for note in report.limitations+result.sample_notes: st.caption(note)
        from exampredict.automatic import evidence
        entries,_=evidence(exams,materials);refs={e['id']:f"{e['file']} · page {e.get('page','?')}" for e in entries}
        if result.mock:
            for identity in sorted({s for q in result.mock.questions for s in q.source_ids}): st.caption(identity+' · '+refs.get(identity,'Source no longer available'))
        st.caption('Text-only extraction can lose diagrams, formula layout and code spacing. AI may misinterpret content or produce incorrect solutions. Dates inferred from file names/headers need checking when ambiguous. Analysis uses a bounded sample, not necessarily every page. Saved AI results are reused; Create another mock only regenerates the exam.')
else:
    st.info('Start with either upload box—or both. AI will choose the question count, type balance, difficulty and practice duration for you.')
    st.caption('With materials only: course-grounded practice with an estimated format. With past exams: inferred historical format and call-aware exam insights. With both: combine course content and exam style.')
