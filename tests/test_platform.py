import tempfile
import unittest
from pathlib import Path
from exampredict.models import Material, MaterialChunk, CourseTopic, CourseOutline, Question
from exampredict.materials import extract_material, apply_catalog, coverage, retrieve_chunks, propose_topics
from exampredict.review import triage, issues
from exampredict.patterns import dated_sittings, rank_topics, alternating_score, yearly_alternation, backtest
from exampredict.storage import WorkspaceStore
from exampredict.llm import LLMService, LLMError
from test_core import paper, FakeClient, mock_exam

ROOT=Path(__file__).resolve().parents[1]

def material(course='History'):
    return Material(id='m1',filename='slides.pdf',course=course,pages=['Revolutions and economic causes.'],chunks=[MaterialChunk(id='m:m1:p1:0',page=1,text='Revolutions and economic causes.',topics=['Revolutions'])])

def dated(day,topics):
    e=paper();e.id=day;e.date=day;e.questions[0].topics=topics
    return e

class MaterialTests(unittest.TestCase):
    def test_separate_role_and_source_pages(self):
        p=ROOT/'data/corpus/20250210_sol.pdf'
        m=extract_material(p.read_bytes(),p.name,'History','notes')
        self.assertIsInstance(m,Material)
        self.assertFalse(hasattr(m,'questions'))
        self.assertEqual(m.category,'notes')
        self.assertTrue(all(1<=c.page<=len(m.pages) for c in m.chunks))
        self.assertEqual(len({c.id for c in m.chunks}),len(m.chunks))
    def test_shared_catalog_and_coverage(self):
        es=[paper()];ms=[material()];topics=[CourseTopic(name='Revolutions',keywords=['revolution','revolutions'])]
        apply_catalog(es,ms,topics)
        rows=coverage(es,ms,topics)
        self.assertEqual(rows[0]['Stato'],'Materiale + esami')
        self.assertEqual(rows[0]['Pagine didattiche'],1)
        self.assertEqual(rows[0]['Domande'],1)
    def test_material_only_topic_not_exam_frequency(self):
        e=paper();e.questions[0].text='Discuss monarchy.'
        m=material();topics=[CourseTopic(name='Revolutions',keywords=['revolution'])]
        m.chunks[0].text='The revolution.'
        apply_catalog([e],[m],topics)
        row=coverage([e],[m],topics)[0]
        self.assertEqual(row['Esami'],0)
        self.assertEqual(row['Stato'],'Solo materiale')
    def test_retrieval_filters_and_budget(self):
        m=material()
        self.assertEqual(retrieve_chunks([m],['Unknown']),[])
        self.assertEqual(retrieve_chunks([m],[],budget=1),[])
        self.assertEqual(retrieve_chunks([m],['Revolutions'])[0]['page'],1)
    def test_proposal_any_subject(self):
        self.assertTrue(propose_topics([material()],[paper()]))

class ReviewTests(unittest.TestCase):
    def readable_paper(self):
        e=paper();e.pages=['A readable full source page with the question and its original source solution text.']
        return e
    def test_readable_question_auto_usable(self):
        e=self.readable_paper();e.questions[0].text='Explain at least two economic and political causes of the revolution, with examples.'
        triage(e)
        self.assertFalse(e.questions[0].needs_review)
        self.assertEqual(e.questions[0].review_origin,'automatic')
    def test_visual_reference_flagged(self):
        e=paper();e.questions[0].text='Visit the following directed graph and label all the vertices in discovery order.'
        triage(e)
        self.assertTrue(e.questions[0].needs_review)
    def test_placeholder_does_not_block_readable_question(self):
        e=self.readable_paper();q=e.questions[0];q.text='Explain at least two economic and political causes of the revolution, with examples.';q.solution='To be done.';q.solution_status='placeholder'
        triage(e)
        self.assertFalse(q.needs_review)
        self.assertTrue(any('Soluzione' in f for f in issues(q,e)))
    def test_manual_approval_survives_recheck(self):
        e=paper();q=e.questions[0];q.review_origin='manual';q.needs_review=False
        triage(e)
        self.assertFalse(q.needs_review)
    def test_short_or_unreadable_page_flagged(self):
        e=paper();e.pages=[''];triage(e)
        self.assertTrue(e.questions[0].needs_review)

class PatternTests(unittest.TestCase):
    def test_missing_dates_excluded_and_same_date_grouped(self):
        e=dated('2025-01-01',['A']);other=e.model_copy(deep=True);other.id='revision';other.questions[0].topics=['B']
        invalid=paper();invalid.date='invalid'
        history=dated_sittings([e,other,paper(),invalid])
        self.assertEqual(len(history),1)
        self.assertEqual(history[0]['topics'],{'A','B'})
    def test_session_filter_explicit(self):
        e=dated('2025-01-01',['A']);e.session='Estiva'
        self.assertEqual(len(dated_sittings([e],'invernale')),0)
        self.assertEqual(len(dated_sittings([e],'estiva')),1)
    def test_alternation_requires_evidence_and_majority_improvement(self):
        self.assertIsNone(alternating_score([1,0,1,0]))
        self.assertIsNone(alternating_score([1]*8))
        self.assertEqual(alternating_score([1,0]*4),1)
    def test_no_gap_boost_claim(self):
        history=dated_sittings([dated(f'2025-0{i+1}-01',['A'] if i<2 else ['B']) for i in range(6)])
        ranked={r['Argomento']:r for r in rank_topics(history,['A','B'])}
        self.assertEqual(ranked['A']['Appelli caricati senza presenza'],4)
        self.assertLess(ranked['A']['Indice sperimentale'],ranked['B']['Indice sperimentale'])
    def test_year_missing_is_not_absence(self):
        history=dated_sittings([dated(f'{y}-01-01',['A'] if y%2 else ['B']) for y in [2019,2020,2021,2023,2024,2025]])
        self.assertEqual(yearly_alternation(history,['A']),[])
    def test_historical_test_has_no_future_topic_leakage(self):
        history=dated_sittings([dated(f'2025-0{i+1}-01',['Known'] if i<4 else ['Future']) for i in range(5)])
        result=backtest(history,k=1)
        self.assertEqual(len(result['trials']),1)
        self.assertNotIn('Future',result['trials'][0]['Scelta indice'])
        self.assertEqual(result['experimental_recall'],0)
    def test_insufficient_history(self):
        self.assertIsNone(backtest([])['baseline_recall'])

class StorageTests(unittest.TestCase):
    def test_persistent_course_separation_and_no_api_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'workspace.sqlite3';store=WorkspaceStore(path)
            e1=paper();e2=paper('Chemistry')
            store.save([e1,e2],[material()],{'History':[CourseTopic(name='Revolutions',keywords=['revolution'])]})
            es,ms,cs=WorkspaceStore(path).load()
            self.assertEqual({e.course for e in es},{'History','Chemistry'})
            self.assertEqual(len(ms),1)
            self.assertIn('History',cs)
            self.assertNotIn(b'OPENAI_API_KEY',path.read_bytes())
    def test_empty_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(WorkspaceStore(Path(tmp)/'db').load(),([],[],{}))

class GroundingTests(unittest.TestCase):
    def test_both_roles_required_in_generation(self):
        result=mock_exam();result.questions[0].source_ids=['abc123:1','m:m1:p1:0']
        client=FakeClient(result)
        generated=LLMService('fake','test',client).generate([paper()],{'theory':1},['Revolutions'],'medium',90,'English','History',[material()])
        self.assertEqual(len(generated.questions),1)
        self.assertIn('teaching_material',client.calls[0]['input'][1]['content'])
    def test_rejects_missing_teaching_citation(self):
        with self.assertRaisesRegex(LLMError,'both'):
            LLMService('fake','test',FakeClient(mock_exam())).generate([paper()],{'theory':1},['Revolutions'],'medium',90,'English','History',[material()])
    def test_rejects_other_course_material(self):
        with self.assertRaisesRegex(LLMError,'teaching passages'):
            LLMService('fake','test',FakeClient(mock_exam())).generate([paper()],{'theory':1},['Revolutions'],'medium',90,'English','History',[material('Chemistry')])
    def test_outline_citations_validated(self):
        outline=CourseOutline(topics=[CourseTopic(name='Revolutions',keywords=['revolution'],source_ids=['invented'])])
        with self.assertRaisesRegex(LLMError,'citations'):
            LLMService('fake','test',FakeClient(outline)).build_outline([material()],'History')
