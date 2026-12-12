"""AppTest runs in an isolated workspace; never changes the student's saved course."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

@unittest.skipUnless(importlib.util.find_spec('streamlit'),'Streamlit not installed')
class StreamlitTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{'EXAMPREDICT_DATA_DIR':self.temp.name});self.env.start()
    def tearDown(self):
        self.env.stop();self.temp.cleanup()
    def app(self):
        from streamlit.testing.v1 import AppTest
        return AppTest.from_file(str(Path(__file__).resolve().parents[1]/'advanced_app.py'),default_timeout=40).run()
    def button(self,at,label): return next(b for b in at.button if b.label==label)
    def test_initial_separate_uploads(self):
        at=self.app();self.assertFalse(at.exception)
        self.assertEqual(len(at.tabs),5)
        self.assertEqual(len(at.session_state['exams']),0)
        self.assertEqual(len(at.session_state['materials']),0)
    def test_corpus_auto_triage_persistence_and_dedup(self):
        at=self.app()
        label='Carica i 10 esami di esempio (Algorithms and Data Structures)'
        self.button(at,label).click().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.session_state['exams']),10)
        self.assertEqual(len(at.session_state['materials']),0)
        usable=sum(not q.needs_review for e in at.session_state['exams'] for q in e.questions)
        self.assertGreater(usable,0)
        self.assertLess(usable,130)
        self.button(at,label).click().run();self.assertFalse(at.exception)
        self.assertEqual(len(at.session_state['exams']),10)
        second=self.app();self.assertFalse(second.exception)
        self.assertEqual(len(second.session_state['exams']),10)
    def test_api_consent_no_request(self):
        at=self.app();self.button(at,'Genera simulazione').click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any('consenso' in e.value for e in at.error))
    def test_new_course_isolated(self):
        at=self.app()
        self.button(at,'Carica i 10 esami di esempio (Algorithms and Data Structures)').click().run()
        next(s for s in at.selectbox if s.label=='Corso').select('＋ Nuovo corso').run()
        next(t for t in at.text_input if t.label=='Nome del nuovo corso').set_value('Storia').run()
        self.assertFalse(at.exception)
        self.assertTrue(any(t.value=='Storia' for t in at.title))
        self.assertEqual([m.value for m in at.metric][:2],['0','0'])
    def test_bulk_approval_only_selected_flag(self):
        at=self.app();self.button(at,'Carica i 10 esami di esempio (Algorithms and Data Structures)').click().run()
        flagged=[(e,q) for e in at.session_state['exams'] for q in e.questions if q.needs_review]
        e,q=flagged[0];token=f'{e.id}:{q.id}'
        next(m for m in at.multiselect if m.label=='Domande che hai verificato').set_value([token]).run()
        next(c for c in at.checkbox if c.label.startswith('Ho verificato i PDF')).check().run()
        self.button(at,'Approva selezionate').click().run()
        self.assertFalse(at.exception)
        remaining=[q for e in at.session_state['exams'] for q in e.questions if q.needs_review]
        self.assertEqual(len(remaining),len(flagged)-1)
    def test_material_topic_links_and_manual_program(self):
        from exampredict.models import Material,MaterialChunk
        at=self.app()
        at.session_state['materials']=[Material(id='test-material',filename='slides.pdf',course='Algorithms and Data Structures',pages=['Binary tree theory and implementation.'],chunks=[MaterialChunk(id='m:test:p1:0',page=1,text='Binary tree theory and implementation.')])]
        at.run();self.assertFalse(at.exception)
        editor=next(t for t in at.text_area if t.label.startswith('Programma ·'))
        editor.set_value('Alberi | tree, BST')
        self.button(at,'Salva programma e collega i documenti').click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state['materials'][0].chunks[0].topics,['Alberi'])
        self.assertEqual(at.session_state['catalogs']['Algorithms and Data Structures'][0].name,'Alberi')
    def test_exam_date_and_session_edit(self):
        at=self.app();self.button(at,'Carica i 10 esami di esempio (Algorithms and Data Structures)').click().run()
        next(t for t in at.text_input if t.label=='Data (YYYY-MM-DD)').set_value('2023-09-06')
        next(t for t in at.text_input if t.label=='Sessione / appello (facoltativo)').set_value('Estiva')
        self.button(at,'Salva data e sessione').click().run()
        self.assertFalse(at.exception)
        edited=next(e for e in at.session_state['exams'] if e.filename=='20230905_sol.pdf')
        self.assertEqual(edited.date,'2023-09-06')
        self.assertEqual(edited.session,'Estiva')
