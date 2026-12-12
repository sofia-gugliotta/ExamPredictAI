"""Local course workspace. Run: python -m streamlit run app.py"""
import hashlib
import json
import os
from datetime import date
from pathlib import Path
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from exampredict.config import configured_model
from exampredict.models import Exam, Material, CourseTopic, Question
from exampredict.extraction import extract_pdf
from exampredict.analysis import local_analysis, frequencies
from exampredict.materials import extract_material, propose_topics, apply_catalog, coverage
from exampredict.review import triage, issues
from exampredict.patterns import dated_sittings, rank_topics, chronology_rows, yearly_alternation, backtest
from exampredict.storage import WorkspaceStore
from exampredict.llm import LLMService
from exampredict.export import markdown, printable_html, corpus_csv

ROOT=Path(__file__).parent
LOCAL=Path(os.getenv('EXAMPREDICT_DATA_DIR',str(ROOT/'local')))
load_dotenv(ROOT/'.env')
st.set_page_config(page_title='ExamPredict · Il tuo corso',page_icon='📚',layout='wide')
try:
    store=WorkspaceStore(LOCAL/'workspace.sqlite3')
    if 'workspace_v2' not in st.session_state:
        saved_exams,saved_materials,saved_catalogs=store.load()
        old=st.session_state.get('exams',[])
        st.session_state.exams=[Exam.model_validate(e.model_dump()) for e in old] if old else saved_exams
        st.session_state.materials=saved_materials
        st.session_state.catalogs=saved_catalogs
        st.session_state.workspace_v2=True
        st.session_state.mock=None
        for e in st.session_state.exams: triage(e)
except Exception:
    st.error('Impossibile aprire il salvataggio locale. Controlla i permessi della cartella local; conserva il database prima di tentare un ripristino.')
    st.stop()
for name,default in [('mock',None),('mock_course',None),('source_pdfs',{}),('import_errors',[])]:
    if name not in st.session_state: st.session_state[name]=default

def save():
    try:
        store.save(st.session_state.exams,st.session_state.materials,st.session_state.catalogs)
    except Exception:
        st.error('Salvataggio locale non riuscito: esporta un backup prima di chiudere.')

def source_path(course,identity):
    safe=hashlib.sha256((course+'\0'+identity).encode()).hexdigest()
    return LOCAL/'pdfs'/f'{safe}.pdf'

def save_source(doc,data):
    path=source_path(doc.course,doc.id);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)

def download_source(doc):
    path=source_path(doc.course,doc.id)
    data=path.read_bytes() if path.exists() else st.session_state.source_pdfs.get(doc.id)
    if not data:
        bundled=ROOT/'data/corpus'/Path(doc.filename).name
        if bundled.exists():
            candidate=bundled.read_bytes()
            if hashlib.sha256(candidate).hexdigest()==doc.id: data=candidate
    if data:
        st.download_button('Apri/scarica il PDF originale',data,Path(doc.filename).name,'application/pdf',key='source_'+doc.id)
    else:
        st.caption('PDF originale non presente in questo backup. Puoi ricaricarlo nella sezione corretta.')

known=sorted({e.course for e in st.session_state.exams}|{m.course for m in st.session_state.materials}|set(st.session_state.catalogs)) or ['Algorithms and Data Structures']
if st.session_state.get('next_course') in known:
    st.session_state.course_select=st.session_state.pop('next_course')
with st.sidebar:
    st.title('📚 ExamPredict')
    chosen=st.selectbox('Corso',known+['＋ Nuovo corso'],key='course_select')
    course=st.text_input('Nome del nuovo corso') if chosen=='＋ Nuovo corso' else chosen
    course=course.strip()
    st.caption('Salvataggio automatico sul Mac. Ogni corso ha materiali, esami e programma separati.')
    with st.expander('Configurazione AI'):
        key=st.text_input('OpenAI API key',value=os.getenv('OPENAI_API_KEY',''),type='password')
        model=st.text_input('Modello',value=configured_model(os.getenv('OPENAI_MODEL')))
        st.caption('Predefinito: GPT-5.4 mini. Il vecchio modello predefinito viene sostituito automaticamente anche se compare ancora nel file .env.')
        consent=st.checkbox('Consento l’invio dei brani selezionati a OpenAI (possibili costi API)')
        st.caption('Importazione, controlli e pattern funzionano localmente. Programma AI e nuove simulazioni richiedono una chiave. La chiave non viene salvata nel database.')
    with st.expander('Backup e ripristino'):
        snapshot={'version':2,'exams':[e.model_dump() for e in st.session_state.exams],
                  'materials':[m.model_dump() for m in st.session_state.materials],
                  'catalogs':{k:[t.model_dump() for t in v] for k,v in st.session_state.catalogs.items()}}
        st.download_button('Scarica backup dei contenuti',json.dumps(snapshot,ensure_ascii=False,indent=2),'exampredict_workspace.json','application/json')
        st.caption('Il backup JSON include testi e metadati, non PDF originali né chiavi. La cartella local contiene anche gli originali.')
        restored=st.file_uploader('Ripristina backup JSON',type=['json'])
        if st.button('Unisci backup',disabled=restored is None):
            try:
                if restored.size>30*1024*1024: raise ValueError('Backup troppo grande.')
                data=json.loads(restored.getvalue())
                if not isinstance(data,dict) or data.get('version') not in [1,2]: raise ValueError('Formato non supportato.')
                es=[Exam.model_validate(e) for e in data['exams']]
                ms=[Material.model_validate(m) for m in data.get('materials',[])]
                cs={k:[CourseTopic.model_validate(t) for t in v] for k,v in data.get('catalogs',{}).items()}
                for e in es:
                    if not 1<=len(e.pages)<=150 or any(not 1<=q.page_start<=q.page_end<=len(e.pages) for q in e.questions): raise ValueError('Pagine non valide.')
                    for q in e.questions: q.review_origin='pending'
                    triage(e)
                for m in ms:
                    if not 1<=len(m.pages)<=150 or any(not 1<=c.page<=len(m.pages) for c in m.chunks): raise ValueError('Pagine non valide.')
                # Validate every object before mutating any session collection.
                st.session_state.exams=list({(e.course,e.id):e for e in es+st.session_state.exams}.values())
                st.session_state.materials=list({(m.course,m.id):m for m in ms+st.session_state.materials}.values())
                st.session_state.catalogs={**cs,**st.session_state.catalogs}
                st.session_state.mock=None;save();st.rerun()
            except (ValueError,TypeError,KeyError,AttributeError): st.error('Backup non valido: nessun contenuto è stato importato.')
if not course:
    st.info('Inserisci il nome del corso nella barra laterale.');st.stop()

def ai():
    if not consent: raise ValueError('Abilita il consenso nella configurazione AI.')
    return LLMService(key,model)

exams=[e for e in st.session_state.exams if e.course==course]
materials=[m for m in st.session_state.materials if m.course==course]
catalog=st.session_state.catalogs.get(course,[])

def reindex():
    apply_catalog(exams,materials,st.session_state.catalogs.get(course,[]))
    for e in exams: triage(e)
    st.session_state.mock=None;save()

def ingest(files,role,category='slides'):
    errors=[];added=0
    for filename,data in files:
        try:
            if role=='material':
                doc=extract_material(data,filename,course,category)
                target=st.session_state.materials
            else:
                doc=triage(local_analysis(extract_pdf(data,filename,course)))
                target=st.session_state.exams
            save_source(doc,data)
            if not any(d.id==doc.id and d.course==course for d in target):
                target.append(doc);added+=1
        except (ValueError,OSError) as exc: errors.append(f'{filename}: {exc}')
    st.session_state.import_errors=errors
    # Lists are recomputed because this run's course views predate the new uploads.
    es=[e for e in st.session_state.exams if e.course==course]
    ms=[m for m in st.session_state.materials if m.course==course]
    if course not in st.session_state.catalogs or not st.session_state.catalogs[course]:
        st.session_state.catalogs[course]=propose_topics(ms,es)
    apply_catalog(es,ms,st.session_state.catalogs[course])
    st.session_state.mock=None;save()
    st.session_state.import_notice=f'{added} nuovi documenti caricati. Duplicati ignorati.'
    st.session_state.next_course=course
    st.rerun()

st.title(course)
st.caption('Materiali del professore + esami passati → programma, pratica e analisi delle ricorrenze.')
a,b,c,d=st.columns(4)
a.metric('Materiali',len(materials));b.metric('Esami',len(exams));c.metric('Argomenti',len(catalog));d.metric('Domande utilizzabili',sum(not q.needs_review for e in exams for q in e.questions))
st.info('Le frequenze descrivono il passato. L’indice sperimentale non è una probabilità di uscita all’esame. Le soluzioni generate vanno verificate.')
if st.session_state.get('import_notice'):
    st.success(st.session_state.pop('import_notice'))
for error in st.session_state.import_errors: st.error(error)
material_tab,exam_tab,program_tab,pattern_tab,practice_tab=st.tabs(['1 · Materiali didattici','2 · Esami passati','3 · Programma del corso','4 · Pattern e priorità','5 · Simulazioni'])

with material_tab:
    st.subheader('Cosa viene insegnato')
    st.write('Carica qui soltanto slide, dispense e appunti. Gli esami hanno una sezione separata.')
    category=st.selectbox('Tipo di materiale',['slides','handout','notes'],format_func=lambda x:{'slides':'Slide del professore','handout':'Dispense / spiegazioni','notes':'Appunti personali'}[x])
    uploaded=st.file_uploader('Materiali del corso · PDF',type=['pdf'],accept_multiple_files=True,key='teaching_upload')
    if st.button('Importa materiali didattici',disabled=not uploaded):
        with st.spinner('Indicizzazione locale per pagina…'): ingest([(f.name,f.getvalue()) for f in uploaded],'material',category)
    st.caption('Massimo 25 MB e 150 pagine per file. PDF testuali; OCR e interpretazione delle immagini non sono inclusi.')
    if materials:
        mid=st.selectbox('Documento didattico',[m.id for m in materials],format_func=lambda x:next(m.filename for m in materials if m.id==x))
        material=next(m for m in materials if m.id==mid)
        st.write(f'{len(material.pages)} pagine · {len(material.chunks)} brani indicizzati')
        download_source(material)
        for warning in material.warnings: st.caption(warning)
        with st.expander('Leggi il testo estratto'):
            page=st.number_input('Pagina del materiale',1,len(material.pages),1)
            st.text(material.pages[page-1] or 'Nessun testo leggibile: serve OCR esterno.')
        if st.button('Rimuovi questo materiale'):
            st.session_state.materials=[m for m in st.session_state.materials if not (m.id==mid and m.course==course)]
            path=source_path(course,mid)
            if path.exists(): path.unlink()
            st.session_state.mock=None;save();st.rerun()
    else: st.info('Puoi iniziare caricando le slide. Anche senza materiali puoi analizzare gli esami, ma le simulazioni saranno basate solo su quelli.')

with exam_tab:
    st.subheader('Come viene valutato il corso')
    uploaded_exams=st.file_uploader('Esami passati e prove con soluzioni · PDF',type=['pdf'],accept_multiple_files=True,key='exam_upload')
    if st.button('Importa esami passati',disabled=not uploaded_exams):
        with st.spinner('Estrazione e controlli automatici…'): ingest([(f.name,f.getvalue()) for f in uploaded_exams],'exam')
    if st.button('Carica i 10 esami di esempio (Algorithms and Data Structures)'):
        ingest([(p.name,p.read_bytes()) for p in sorted((ROOT/'data/corpus').glob('*.pdf'))],'exam')
    st.caption('Sono disponibili 10 dei 16 allegati della conversazione originale. Gli altri sei possono essere caricati qui.')
    if exams:
        st.success('Revisione selettiva: le domande senza anomalie rilevate sono utilizzabili automaticamente. Non serve approvarle una per una.')
        st.caption('I controlli cercano testo incompleto, scansioni, caratteri illeggibili e riferimenti a figure. Non certificano formule, soluzioni o classificazioni. Una soluzione mancante non blocca una domanda leggibile.')
        flagged=[(e,q) for e in exams for q in e.questions if q.needs_review]
        st.write(f'**{len(flagged)} domande da controllare** nel corso · {sum(not q.needs_review for e in exams for q in e.questions)} già utilizzabili')
        if flagged:
            with st.expander('Controlla e approva più domande insieme'):
                labels={f'{e.id}:{q.id}':(e,q) for e,q in flagged}
                selection=st.multiselect('Domande che hai verificato',list(labels),format_func=lambda x:f'{labels[x][0].filename} · domanda {labels[x][1].number}: {labels[x][1].review_notes}')
                confirmed=st.checkbox('Ho verificato i PDF e corretto eventuali dati/figure mancanti per le domande selezionate')
                if st.button('Approva selezionate',disabled=not selection or not confirmed):
                    for token in selection:
                        q=labels[token][1];q.needs_review=False;q.review_origin='manual'
                    st.session_state.mock=None;save();st.rerun()
        eid=st.selectbox('Esame',[e.id for e in exams],format_func=lambda x:next(e.filename for e in exams if e.id==x))
        exam=next(e for e in exams if e.id==eid)
        download_source(exam)
        with st.form('metadata_'+eid):
            st.caption('La data può essere ricavata dal nome del file: correggila se necessario. La sessione è una tua etichetta (es. estiva, invernale).')
            examdate=st.text_input('Data (YYYY-MM-DD)',exam.date or '')
            session=st.text_input('Sessione / appello (facoltativo)',exam.session)
            if st.form_submit_button('Salva data e sessione'):
                try:
                    parsed=date.fromisoformat(examdate).isoformat() if examdate else None
                    exam.date=parsed;exam.session=session.strip();save();st.rerun()
                except ValueError: st.error('Inserisci YYYY-MM-DD oppure lascia vuoto.')
        if st.button('Classifica questo esame con AI'):
            try:
                with st.spinner('Analisi di argomenti e tipi…'):
                    result=triage(ai().analyze(exam,[t.name for t in catalog]))
                st.session_state.exams=[result if e.id==exam.id and e.course==course else e for e in st.session_state.exams]
                st.session_state.mock=None;save();st.rerun()
            except ValueError as exc: st.error(str(exc))
        only_flags=st.checkbox('Mostra solo domande da controllare',value=True)
        visible=[q for q in exam.questions if q.needs_review or not only_flags]
        if not visible: st.info('Nessuna domanda da controllare in questo esame. Disattiva il filtro per consultarle tutte.')
        if visible:
            qid=st.selectbox('Domanda',[q.id for q in visible],format_func=lambda x:'Domanda '+next(q.number for q in visible if q.id==x))
            q=next(q for q in visible if q.id==qid)
            st.caption(f'Pagine {q.page_start}–{q.page_end} · stato: {q.review_origin}')
            for flag in issues(q,exam): st.warning(flag)
            with st.form('question_'+qid):
                body=st.text_area('Testo della domanda',q.text,height=230)
                solution=st.text_area('Soluzione originale (può mancare)',q.solution,height=160)
                labels=st.text_input('Argomenti, separati da virgola',', '.join(q.topics))
                kinds=['theory','technical','numerical','multiple_choice','other']
                kind=st.selectbox('Tipo di domanda',kinds,index=kinds.index(q.kind))
                checked=st.checkbox('Ho controllato e corretto questa domanda',value=q.review_origin=='manual')
                if st.form_submit_button('Salva domanda'):
                    if not body.strip(): st.error('Il testo non può essere vuoto.')
                    else:
                        q.text=body.strip();q.solution=solution.strip();q.topics=[t.strip() for t in labels.split(',') if t.strip()] or ['Unclassified'];q.kind=kind
                        from exampredict.extraction import PLACEHOLDER
                        q.solution_status=('placeholder' if PLACEHOLDER.search(q.solution) else 'present') if q.solution else 'missing'
                        q.review_origin='manual' if checked else 'pending'
                        q.needs_review=not checked;triage(exam);st.session_state.mock=None;save();st.rerun()
        with st.expander('Testo integrale / formati non riconosciuti'):
            page=st.number_input('Pagina dell’esame',1,len(exam.pages),1)
            st.text(exam.pages[page-1])
            st.caption('Se le intestazioni non sono riconosciute, usa la classificazione AI per estrarre le domande oppure aggiungile qui.')
            with st.form('add_'+eid):
                new_text=st.text_area('Nuova domanda')
                new_page=st.number_input('Pagina sorgente',1,len(exam.pages),1)
                if st.form_submit_button('Aggiungi domanda') and new_text.strip():
                    question=Question(id=f'{eid[:12]}:{len(exam.questions)+1}',number=str(len(exam.questions)+1),text=new_text.strip(),page_start=new_page,page_end=new_page)
                    exam.questions.append(question);local_analysis(exam);triage(exam);save();st.rerun()
        st.dataframe(pd.DataFrame([{'Domanda':q.number,'Tipo':q.kind,'Argomenti':', '.join(q.topics),'Controllo':q.review_origin,'Problemi':q.review_notes} for q in exam.questions]),hide_index=True)
        if st.button('Rimuovi questo esame'):
            st.session_state.exams=[e for e in st.session_state.exams if not(e.id==eid and e.course==course)]
            path=source_path(course,eid)
            if path.exists(): path.unlink()
            st.session_state.mock=None;save();st.rerun()

with program_tab:
    st.subheader('Collega spiegazioni e prove d’esame')
    st.caption('Le proposte locali sono parole frequenti, non un programma semanticamente verificato. Modificale oppure costruisci un programma con AI dai materiali.')
    left,right=st.columns(2)
    if left.button('Ricalcola proposte locali'):
        st.session_state.catalogs[course]=propose_topics(materials,exams);reindex();st.rerun()
    if right.button('Costruisci programma dai materiali con AI'):
        try:
            with st.spinner('Lettura di un campione di brani e costruzione del programma…'):
                outline=ai().build_outline(materials,course)
            st.session_state.catalogs[course]=outline.topics;reindex();st.rerun()
        except ValueError as exc: st.error(str(exc))
    st.caption('L’AI usa fino a 30 brani e 45.000 caratteri, distribuiti fra documenti: non garantisce la copertura integrale di tutti i materiali. Controlla gli argomenti mancanti.')
    with st.form('catalog_'+course):
        text=st.text_area('Programma · una riga per argomento: nome | parola chiave, altra parola chiave',
                          '\n'.join(t.name+' | '+', '.join(t.keywords) for t in catalog),height=240,
                          help='Esempio: Grafi | graph, DFS, BFS, shortest path\nOgni corso può avere un proprio programma.')
        if st.form_submit_button('Salva programma e collega i documenti'):
            try:
                topics=[]
                for line in text.splitlines():
                    if not line.strip(): continue
                    name,sep,keywords=line.partition('|');name=name.strip()
                    if not name: raise ValueError('Ogni argomento deve avere un nome.')
                    previous=next((t for t in catalog if t.name==name),None)
                    topics.append(CourseTopic(name=name,keywords=[k.strip() for k in keywords.split(',') if k.strip()] or [name],description=previous.description if previous else '',source_ids=previous.source_ids if previous else []))
                if len({t.name.casefold() for t in topics})!=len(topics): raise ValueError('Usa nomi di argomento distinti.')
                st.session_state.catalogs[course]=topics;reindex();st.rerun()
            except ValueError as exc: st.error(str(exc))
    rows=coverage(exams,materials,catalog)
    if rows: st.dataframe(pd.DataFrame(rows),hide_index=True)
    if catalog:
        selected_topic=st.selectbox('Esplora un argomento',[t.name for t in catalog])
        topic=next(t for t in catalog if t.name==selected_topic)
        if topic.description: st.write(topic.description)
        st.write('**Dove studiarlo**')
        matches=[(m,c) for m in materials for c in m.chunks if selected_topic in c.topics]
        for m,chunk in matches[:15]:
            with st.expander(f'{m.filename} · pagina {chunk.page}'):
                st.text(chunk.text);st.caption('Riferimento: '+chunk.id)
        if not matches: st.caption('Nessun brano collegato: prova sinonimi o verifica il materiale caricato.')
        st.write('**Dove è stato chiesto**')
        records=[{'Esame':e.filename,'Data':e.date,'Sessione':e.session,'Domanda':q.number,'Punti':q.points} for e in exams for q in e.questions if selected_topic in q.topics]
        if records: st.dataframe(pd.DataFrame(records),hide_index=True)
        else: st.caption('Non compare nelle domande estratte e classificate. Questo non significa che non possa essere chiesto.')

with pattern_tab:
    st.subheader('Frequenze, cronologia e ipotesi da verificare')
    st.caption('Comprende tutte le domande estratte, anche quelle segnalate: errori di estrazione o etichettatura possono alterare i risultati. I pattern dipendono solo dagli esami, non dal numero di slide.')
    topic_rows,type_rows=frequencies(exams)
    if topic_rows:
        frame=pd.DataFrame(topic_rows).rename(columns={'topic':'Argomento','exam_percent':'Esami %','exams':'Esami','questions':'Domande'})
        st.bar_chart(frame.set_index('Argomento')['Esami %'])
        st.dataframe(frame,hide_index=True)
        st.caption('Percentuale = esami distinti con l’argomento / tutti gli esami caricati del corso. Argomenti multipli possono superare complessivamente il 100%.')
    if type_rows: st.bar_chart(pd.DataFrame(type_rows).set_index('type')['questions'])
    sessions=sorted({e.session for e in exams if e.session})
    session_filter=st.selectbox('Filtra la cronologia per sessione',['Tutte']+sessions)
    history=dated_sittings(exams,'' if session_filter=='Tutte' else session_filter)
    vocabulary=sorted({t for s in history for t in s['topics']})
    st.write(f'**{len(history)} date distinte utilizzabili** · {sum(not e.date for e in exams)} esami senza data')
    st.caption('Versioni dello stesso giorno sono raggruppate. Le sessioni sono etichette inserite nella scheda esame; nessuna sessione viene indovinata. L’assenza indica solo che l’argomento non compare nelle prove caricate, non in tutti gli appelli realmente svolti.')
    rankings=rank_topics(history,vocabulary)
    if rankings:
        st.dataframe(pd.DataFrame(rankings),hide_index=True)
        st.warning('Indice sperimentale 0–100: combina frequenza, ultime tre date e un eventuale andamento alternato. È una priorità relativa, NON una probabilità e non significa che un argomento “debba uscire” perché manca da tempo.')
        with st.expander('Presenze per data (1 = presente, 0 = non rilevato)'):
            st.dataframe(pd.DataFrame(chronology_rows(history,vocabulary)),hide_index=True)
        yearly=yearly_alternation(history,vocabulary)
        if yearly: st.dataframe(pd.DataFrame(yearly),hide_index=True)
        else: st.caption('Alternanza annuale: nessuna evidenza sufficiente. Servono almeno sei anni consecutivi rappresentati; gli anni senza prove non sono considerati assenze.')
        k=st.number_input('Quanti argomenti confrontare nel test storico',1,max(1,min(10,len(vocabulary))),min(3,len(vocabulary)))
        result=backtest(history,k=k)
        st.write('**Controllo sulle prove storiche successive**')
        st.caption('Ogni previsione usa soltanto gli appelli precedenti. Il programma/etichette rimane quello attuale: è un controllo esplorativo, non una valutazione indipendente. Recall = quota di argomenti della prova successiva inclusa nei primi K suggeriti; non misura domande esatte né difficoltà.')
        if result['trials']:
            x,y=st.columns(2)
            x.metric('Recall media · sola frequenza',f"{result['baseline_recall']:.0%}")
            y.metric('Recall media · indice sperimentale',f"{result['experimental_recall']:.0%}")
            st.dataframe(pd.DataFrame(result['trials']),hide_index=True)
        st.info(result['conclusion'])
    st.download_button('Esporta domande e metadati CSV',corpus_csv(exams),'domande.csv','text/csv')

with practice_tab:
    st.subheader('Una simulazione costruita sul tuo corso')
    usable=[q for e in exams for q in e.questions if not q.needs_review]
    st.write(f'{len(usable)} domande di esempio utilizzabili · {len(materials)} materiali didattici disponibili')
    if not materials: st.warning('Non hai caricato materiali: la simulazione potrà usare soltanto gli esami passati.')
    st.caption('Con materiali caricati, ogni domanda generata deve citare sia un brano didattico sia un esempio d’esame. Le fonti sono riferimenti allo stile/contenuto, non una prova di correttezza della soluzione.')
    topics=st.multiselect('Argomenti (vuoto = tutti gli argomenti disponibili)',sorted({t for q in usable for t in q.topics}))
    kinds=['theory','technical','numerical','multiple_choice','other']
    labels=['Teoria','Esercizi tecnici','Calcoli','Scelta multipla','Altro']
    counts={k:sum(q.kind==k for q in usable) for k in kinds}
    dominant=max(kinds,key=lambda k:counts[k]) if usable else 'technical'
    cols=st.columns(5)
    mix={k:col.number_input(label,0,20,3 if k==dominant else 0) for col,k,label in zip(cols,kinds,labels)}
    a,b,c=st.columns(3)
    difficulty=a.selectbox('Difficoltà',['easy','medium','hard'],index=1)
    duration=b.number_input('Durata in minuti',10,300,90,step=5)
    language=c.selectbox('Lingua',['Italiano','English'])
    if st.button('Genera simulazione',type='primary'):
        st.session_state.mock=None
        try:
            with st.spinner('Preparazione e verifica strutturale della simulazione…'):
                mock=ai().generate(exams,mix,topics,difficulty,duration,language,course,materials=materials)
            st.session_state.mock=mock;st.session_state.mock_course=course
        except ValueError as exc: st.error(str(exc))
    if st.session_state.mock is not None and st.session_state.mock_course==course:
        mock=st.session_state.mock
        solutions=st.checkbox('Mostra soluzioni suggerite e riferimenti')
        st.markdown(markdown(mock,solutions))
        refs={q.id:f'{e.filename}, domanda {q.number}, pp. {q.page_start}–{q.page_end}' for e in exams for q in e.questions}
        refs.update({c.id:f'{m.filename}, pagina {c.page}' for m in materials for c in m.chunks})
        with st.expander('Fonti effettivamente citate'):
            for identity in sorted({s for q in mock.questions for s in q.source_ids}): st.write(f'{identity} · {refs.get(identity,"Non disponibile")}')
        st.download_button('Scarica Markdown',markdown(mock,solutions),'simulazione.md','text/markdown')
        st.download_button('Scarica HTML stampabile',printable_html(mock,solutions),'simulazione.html','text/html')
        st.caption('Apri HTML nel browser e scegli Stampa → Salva come PDF. Le soluzioni vengono incluse solo se attivi il relativo interruttore.')
        if solutions: st.download_button('Scarica esame e soluzioni JSON',mock.model_dump_json(indent=2),'simulazione_soluzioni.json','application/json')

save()
