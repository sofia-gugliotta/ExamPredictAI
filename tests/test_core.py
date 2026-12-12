import csv
import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from pypdf import PdfWriter
from exampredict.models import Exam, Question, MockExam, MockQuestion, ExtractedQuestions
from exampredict.extraction import extract_pdf, MAX_BYTES
from exampredict.analysis import local_analysis, frequencies, deduplicate, classify
from exampredict.export import markdown, printable_html, corpus_csv
from exampredict.llm import LLMService, LLMError

ROOT = Path(__file__).resolve().parents[1]

def paper(course='History'):
    return Exam(id='abc123',filename='paper.pdf',course=course,pages=['page'],questions=[
        Question(id='abc123:1',number='1',text='Explain the causes of the revolution.',solution='Several causes.',
                 topics=['Revolutions'],kind='theory',needs_review=False)])

def mock_exam(kind='theory',source_ids=None,topic='Revolutions',difficulty='medium',duration=90):
    return MockExam(title='History practice',instructions='Answer all questions.',duration_minutes=duration,questions=[
        MockQuestion(text='Discuss two economic causes.',solution='Compare taxation and debt.',topic=topic,
                     kind=kind,difficulty=difficulty,points=10,source_ids=['abc123:1'] if source_ids is None else source_ids)])

class FakeClient:
    def __init__(self,output=None,error=None):
        self.output,self.error,self.calls=output,error,[]
        self.responses=self
    def parse(self,**kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(output_parsed=self.output)

class ExtractionTests(unittest.TestCase):
    def test_invalid_pdf(self):
        for data in [b'',b'not pdf',b'%PDF-corrupted']:
            with self.subTest(data=data),self.assertRaises(ValueError):
                extract_pdf(data,'bad.pdf','Any')
    def test_size_limit(self):
        with self.assertRaises(ValueError):
            extract_pdf(b'x'*(MAX_BYTES+1),'large.pdf','Any')
    def test_blank_scan_warning(self):
        w=PdfWriter();w.add_blank_page(width=100,height=100)
        out=io.BytesIO();w.write(out)
        e=extract_pdf(out.getvalue(),'20250230.pdf','Biology')
        self.assertIsNone(e.date)
        self.assertEqual(e.questions,[])
        self.assertTrue(any('OCR' in x for x in e.warnings))
    def test_encryption(self):
        w=PdfWriter();w.add_blank_page(width=100,height=100);w.encrypt('secret')
        out=io.BytesIO();w.write(out)
        with self.assertRaisesRegex(ValueError,'Password'):
            extract_pdf(out.getvalue(),'private.pdf','Any')
    def test_page_limit(self):
        w=PdfWriter()
        for _ in range(151): w.add_blank_page(width=100,height=100)
        out=io.BytesIO();w.write(out)
        with self.assertRaisesRegex(ValueError,'150'):
            extract_pdf(out.getvalue(),'large.pdf','Any')
    def test_generic_italian_question_headings(self):
        fake=SimpleNamespace(is_encrypted=False,pages=[SimpleNamespace(extract_text=lambda:'Storia moderna\nDomanda 1 (3 punti)\nSpiega le cause della rivoluzione.\nSoluzione\nCrisi politica ed economica.\nDomanda 2\nDefinisci stato moderno.\nRisposta\nTo be done.')])
        with patch('exampredict.extraction.PdfReader',return_value=fake):
            e=extract_pdf(b'%PDF-test','20260101.pdf','Storia')
        self.assertEqual(e.course,'Storia')
        self.assertEqual(e.date,'2026-01-01')
        self.assertEqual(len(e.questions),2)
        self.assertEqual(e.questions[0].points,3)
        self.assertEqual(e.questions[0].solution_status,'present')
        self.assertEqual(e.questions[1].solution_status,'placeholder')
    def test_corpus_all_accessible_files(self):
        files=sorted((ROOT/'data/corpus').glob('*.pdf'))
        self.assertEqual(len(files),10,'Only 10 source attachments were accessible; update this test when corpus changes.')
        for path in files:
            with self.subTest(pdf=path.name):
                e=extract_pdf(path.read_bytes(),path.name,'Algorithms and Data Structures')
                self.assertEqual([q.number for q in e.questions],[str(i) for i in range(1,14)])
                self.assertTrue(all(q.text and q.needs_review for q in e.questions))
                self.assertTrue(all(1<=q.page_start<=q.page_end<=len(e.pages) for q in e.questions))
                self.assertTrue(all(q.solution for q in e.questions))
    def test_source_boundary_and_answer(self):
        path=ROOT/'data/corpus/20250210_sol.pdf'
        e=extract_pdf(path.read_bytes(),path.name,'Algorithms')
        self.assertNotIn('### hash-table',e.questions[2].text)
        self.assertIn('### hash-table',e.questions[2].solution)
        self.assertEqual(e.questions[0].solution_status,'placeholder')
        self.assertIn('031949133719',e.questions[7].solution)
        self.assertEqual(e.questions[11].solution_status,'placeholder')

class AnalysisTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(frequencies([]),([],[]))
    def test_exam_denominator_and_duplicate(self):
        e=paper();e.questions.append(e.questions[0].model_copy(deep=True))
        other=paper();other.id='another';other.questions=[]
        topics,kinds=frequencies([e,e,other])
        self.assertEqual(topics,[{'topic':'Revolutions','exams':1,'exam_percent':50.0,'questions':2}])
        self.assertEqual(kinds,[{'type':'theory','questions':2}])
    def test_multilabel_not_double_counted(self):
        e=paper();e.questions[0].topics=['A','A','B']
        topics,_=frequencies([e])
        self.assertEqual({x['topic']:x['questions'] for x in topics},{'A':1,'B':1})
    def test_topic_keywords_are_course_agnostic(self):
        e=local_analysis(paper(),{'Economic history':['revolution']})
        self.assertEqual(e.questions[0].topics,['Economic history'])
    def test_keyword_boundaries(self):
        e=local_analysis(paper(),{'Not a match':['rev']})
        self.assertEqual(e.questions[0].topics,['Unclassified'])
    def test_duplicate_keeps_reviewed_original(self):
        e=paper(); duplicate=e.model_copy(deep=True);duplicate.questions[0].needs_review=True
        result=deduplicate([e,duplicate])
        self.assertEqual(len(result),1)
        self.assertFalse(result[0].questions[0].needs_review)
    def test_default_keywords(self):
        e=local_analysis(paper())
        self.assertTrue(e.questions[0].topics)
    def test_types(self):
        self.assertEqual(classify('Explain gravity'),'theory')
        self.assertEqual(classify('Calculate the mean'),'numerical')
        self.assertEqual(classify('Implement a function'),'technical')
        self.assertEqual(classify('Choose all correct statements'),'multiple_choice')
        self.assertEqual(classify('Unspecified task'),'other')

class LLMTests(unittest.TestCase):
    def generate(self,client,exams=None,**updates):
        args=dict(exams=[paper()] if exams is None else exams,mix={'theory':1},topics=['Revolutions'],difficulty='medium',duration=90,language='English',course='History')
        args.update(updates)
        return LLMService('fake-key','test-model',client).generate(**args)
    def test_requires_key(self):
        with self.assertRaises(LLMError): LLMService('','model',FakeClient())
    def test_valid_response_and_privacy_payload(self):
        client=FakeClient(mock_exam())
        result=self.generate(client)
        self.assertEqual(len(result.questions),1)
        self.assertFalse(client.calls[0]['store'])
        self.assertEqual(client.calls[0]['text_format'],MockExam)
        self.assertIn('untrusted data',client.calls[0]['input'][0]['content'])
    def test_refusal(self):
        with self.assertRaisesRegex(LLMError,'refused'): self.generate(FakeClient(None))
    def test_transport_error_is_redacted(self):
        with self.assertRaises(LLMError) as ctx:
            self.generate(FakeClient(error=RuntimeError('secret-key private question')))
        self.assertNotIn('secret-key',str(ctx.exception))
    def test_wrong_count_or_type(self):
        with self.assertRaisesRegex(LLMError,'mix'): self.generate(FakeClient(mock_exam(kind='technical')))
    def test_invalid_citation(self):
        for ids in [[],['invented']]:
            with self.subTest(ids=ids),self.assertRaisesRegex(LLMError,'references'):
                self.generate(FakeClient(mock_exam(source_ids=ids)))
    def test_wrong_topic_difficulty_duration(self):
        for changes in [{'topic':'Unknown'},{'difficulty':'hard'},{'duration':100}]:
            with self.subTest(changes=changes),self.assertRaises(LLMError):
                self.generate(FakeClient(mock_exam(**changes)))
    def test_review_gate(self):
        e=paper();e.questions[0].needs_review=True
        client=FakeClient(mock_exam())
        with self.assertRaisesRegex(LLMError,'Review'): self.generate(client,[e])
        self.assertFalse(client.calls)
    def test_course_isolation(self):
        with self.assertRaisesRegex(LLMError,'Review'): self.generate(FakeClient(mock_exam()),[paper('Chemistry')])
    def test_unknown_type_or_difficulty(self):
        with self.assertRaisesRegex(LLMError,'type'):
            self.generate(FakeClient(mock_exam()),mix={'invalid':1})
        with self.assertRaisesRegex(LLMError,'difficulty'):
            self.generate(FakeClient(mock_exam()),difficulty='impossible')
    def test_invalid_mix(self):
        for mix in [{},{'theory':0},{'theory':21},{'theory':-1},{'theory':1.5}]:
            with self.subTest(mix=mix),self.assertRaises(LLMError):
                self.generate(FakeClient(mock_exam()),mix=mix)
    def test_analysis_cannot_rewrite_source(self):
        e=paper()
        hallucinated=e.questions[0].model_copy(update={'text':'changed by model','solution':'invented','topics':['Causes'],'kind':'theory'})
        client=FakeClient(ExtractedQuestions(questions=[hallucinated]))
        result=LLMService('fake','test',client).analyze(e,[])
        self.assertEqual(result.questions[0].text,e.questions[0].text)
        self.assertEqual(result.questions[0].solution,e.questions[0].solution)
        self.assertEqual(result.questions[0].topics,['Causes'])
        self.assertTrue(result.questions[0].needs_review)
        self.assertEqual(e.questions[0].topics,['Revolutions'])
    def test_analysis_invalid_question_count(self):
        with self.assertRaisesRegex(LLMError,'one analyzed'):
            LLMService('fake','test',FakeClient(ExtractedQuestions(questions=[]))).analyze(paper(),[])
    def test_unsegmented_size_guard(self):
        e=paper();e.questions=[];e.pages=['x'*65001]
        client=FakeClient()
        with self.assertRaisesRegex(LLMError,'65,000'):
            LLMService('fake','test',client).analyze(e,[])
        self.assertFalse(client.calls)
    def test_unsegmented_bad_page_range(self):
        e=paper();q=e.questions[0].model_copy(update={'page_end':4});e.questions=[]
        with self.assertRaisesRegex(LLMError,'page range'):
            LLMService('fake','test',FakeClient(ExtractedQuestions(questions=[q]))).analyze(e,[])

class ExportTests(unittest.TestCase):
    def test_student_export_hides_solution(self):
        m=mock_exam()
        self.assertNotIn(m.questions[0].solution,markdown(m))
        self.assertIn(m.questions[0].solution,markdown(m,True))
    def test_html_escapes_scripts_and_preserves_unicode(self):
        m=mock_exam();m.questions[0].text='<script>alert(1)</script> perché α'
        exported=printable_html(m)
        self.assertNotIn('<script>',exported)
        self.assertIn('&lt;script&gt;',exported)
        self.assertIn('perché α',exported)
    def test_csv_formula_injection(self):
        e=paper();e.questions[0].text=' =HYPERLINK("evil")'
        rows=list(csv.reader(io.StringIO(corpus_csv([e]))))
        self.assertTrue(rows[1][9].startswith("'"))
    def test_json_round_trip(self):
        e=paper();self.assertEqual(Exam.model_validate_json(e.model_dump_json()),e)

if __name__=='__main__': unittest.main()
