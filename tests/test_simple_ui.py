import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from exampredict.storage import WorkspaceStore
from exampredict.models import MockExam,MockQuestion
from exampredict.automatic import Understanding
from exampredict.automatic import TimelineNarrative
from test_core import paper
from test_platform import material
from test_automatic import understanding

class FakeAutomaticService:
    calls=[]
    def __init__(self,key,model):
        if not key: raise ValueError('Set an API key first.')
        self.model=model
    def _parse(self,schema,instruction,payload):
        self.calls.append(schema.__name__)
        if schema is Understanding:
            return understanding(payload['evidence'],payload['recognized_question_count'] or 1)
        if schema is TimelineNarrative:
            return TimelineNarrative(summary='Limited evidence for this call.',observations=[],limitations=['Small sample.'])
        if schema is MockExam:
            refs=[e['id'] for e in payload['evidence'] if e['role'] in ['teaching','exam_question']]
            return MockExam(title='Your practice paper',instructions='Answer all.',duration_minutes=60,questions=[MockQuestion(text='Discuss two causes of a revolution.',solution='Political and economic causes.',kind='theory',topic='Revolutions',difficulty='medium',points=10,source_ids=refs)])
        raise AssertionError(schema)

class SimpleUITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'EXAMPREDICT_DATA_DIR':self.tmp.name,'OPENAI_API_KEY':'','OPENAI_MODEL':''});self.env.start();FakeAutomaticService.calls=[]
    def tearDown(self): self.env.stop();self.tmp.cleanup()
    def app(self): return AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'),default_timeout=30).run()
    def seed(self,es,ms): WorkspaceStore(Path(self.tmp.name)/'workspace.sqlite3').save(es,ms,{})
    def test_simple_screen_has_no_question_count_controls(self):
        at=self.app();self.assertFalse(at.exception)
        self.assertTrue(next(b for b in at.button if b.label=='Analyze my course').disabled)
        self.assertFalse(any('question' in n.label.lower() or 'difficulty' in n.label.lower() for n in at.number_input))
    def test_materials_only_one_action_and_saved_result(self):
        self.seed([],[material()]);at=self.app()
        with patch('exampredict.llm.LLMService',FakeAutomaticService):
            next(t for t in at.text_input if t.label=='OpenAI API key').set_value('fake').run()
            next(b for b in at.button if b.label=='Analyze my course').click().run()
        self.assertFalse(at.exception)
        self.assertEqual(FakeAutomaticService.calls,['Understanding','MockExam'])
        self.assertTrue(any('Materials-only' in w.value for w in at.warning))
        fresh=self.app();self.assertFalse(fresh.exception)
        self.assertTrue(any('Your mock exam' in t.value for t in fresh.subheader))
    def test_both_collections_automatic_timeline_and_generation(self):
        e=paper();e.date='2025-02-10';self.seed([e],[material()]);at=self.app()
        with patch('exampredict.llm.LLMService',FakeAutomaticService):
            next(t for t in at.text_input if t.label=='OpenAI API key').set_value('fake').run()
            next(b for b in at.button if b.label=='Analyze my course').click().run()
        self.assertFalse(at.exception)
        self.assertEqual(FakeAutomaticService.calls,['Understanding','TimelineNarrative','MockExam'])
        self.assertTrue(any('Exam outlook' in s.value for s in at.subheader))
    def test_no_key_gives_actionable_error_without_crash(self):
        self.seed([paper()],[]);at=self.app()
        next(b for b in at.button if b.label=='Analyze my course').click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any('key' in e.value.lower() for e in at.error))
    def test_repeated_analyze_reuses_saved_ai_results(self):
        self.seed([],[material()]);at=self.app()
        with patch('exampredict.llm.LLMService',FakeAutomaticService):
            next(t for t in at.text_input if t.label=='OpenAI API key').set_value('fake').run()
            next(b for b in at.button if b.label=='Analyze my course').click().run()
            calls=list(FakeAutomaticService.calls)
            next(b for b in at.button if b.label=='Analyze my course').click().run()
        self.assertFalse(at.exception)
        self.assertEqual(FakeAutomaticService.calls,calls)
    def test_mock_failure_keeps_analysis_for_retry(self):
        class FailMock(FakeAutomaticService):
            def _parse(self,schema,instruction,payload):
                if schema is MockExam: raise ValueError('Temporary generation failure.')
                return super()._parse(schema,instruction,payload)
        self.seed([],[material()]);at=self.app()
        with patch('exampredict.llm.LLMService',FailMock):
            next(t for t in at.text_input if t.label=='OpenAI API key').set_value('fake').run()
            next(b for b in at.button if b.label=='Analyze my course').click().run()
        self.assertFalse(at.exception)
        self.assertEqual(FakeAutomaticService.calls,['Understanding'])
        with patch('exampredict.llm.LLMService',FakeAutomaticService):
            next(b for b in at.button if b.label=='Retry mock generation').click().run()
        self.assertFalse(at.exception)
        self.assertEqual(FakeAutomaticService.calls,['Understanding','MockExam'])
