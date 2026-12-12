import json
import unittest
from datetime import date
from exampredict.models import CourseTopic,MockQuestion,MockExam
from exampredict.automatic import Understanding,QuestionLabel,InferredFormat,TypeMix,analyze_course,generate_automatic,fingerprint,expected_count,evidence
from exampredict.llm import LLMService,LLMError
from exampredict.calendar_patterns import next_call,call_insights,call_backtest,bins_for
from test_core import paper,FakeClient
from test_platform import material,dated

def understanding(entries,count=1):
    return Understanding(summary='A course about revolutions.',language='English',
        topics=[CourseTopic(name='Revolutions',keywords=['revolution'],source_ids=[entries[0]['id']])],
        labels=[QuestionLabel(id=e['id'],topics=['Revolutions'],kind='theory',family='Causes of revolutions') for e in entries if e['role']=='exam_question'],
        format=InferredFormat(question_count=count,mix=TypeMix(theory=count,technical=0,numerical=0,multiple_choice=0,other=0),difficulty='medium',duration_minutes=60,duration_basis='estimated',duration_evidence='',duration_source_id='',explanation='Inferred from past papers when available.'),limitations=['Text extraction needs checking.'])

class AutomaticTests(unittest.TestCase):
    def service_and_result(self,es,ms,count=1):
        entries,_=evidence(es,ms)
        client=FakeClient(understanding(entries,count))
        service=LLMService('fake','test',client)
        return service,client,analyze_course(service,es,ms,'History')
    def test_materials_only_has_estimated_format_and_no_labels(self):
        _,_,result=self.service_and_result([],[material()],2)
        self.assertEqual(result.source_mode,'materials_only')
        self.assertEqual(result.understanding.labels,[])
        self.assertEqual(result.understanding.format.question_count,2)
    def test_exams_only_no_manual_review_gate(self):
        e=paper();e.questions[0].needs_review=True
        _,_,result=self.service_and_result([e],[])
        self.assertEqual(result.source_mode,'exams_only')
    def test_both_source_roles(self):
        _,_,result=self.service_and_result([paper()],[material()])
        self.assertEqual(result.source_mode,'both')
    def test_wrong_source_count_rejected(self):
        entries,_=evidence([paper()],[])
        with self.assertRaisesRegex(LLMError,'structure'):
            analyze_course(LLMService('fake','test',FakeClient(understanding(entries,2))),[paper()],[],'History')
    def test_unknown_question_labels_rejected(self):
        entries,_=evidence([paper()],[]);u=understanding(entries);u.labels[0].id='invented'
        with self.assertRaisesRegex(LLMError,'labels'):
            analyze_course(LLMService('fake','test',FakeClient(u)),[paper()],[],'History')
    def test_timing_must_have_exact_exam_quote_and_match(self):
        e=paper();e.pages=['Exam duration: 90 minutes. Answer every question.']
        entries,_=evidence([e],[]);u=understanding(entries)
        u.format.duration_basis='observed';u.format.duration_source_id=next(x['id'] for x in entries if x['role']=='exam_page');u.format.duration_evidence='90 minutes'
        with self.assertRaisesRegex(LLMError,'quoted time'):
            analyze_course(LLMService('fake','test',FakeClient(u)),[e],[],'History')
        u.format.duration_minutes=90
        result=analyze_course(LLMService('fake','test',FakeClient(u)),[e],[],'History')
        self.assertEqual(result.understanding.format.duration_basis,'observed')
    def test_material_only_generation_cites_material(self):
        service,client,result=self.service_and_result([],[material()])
        client.output=MockExam(title='Practice',instructions='Answer all.',duration_minutes=60,questions=[MockQuestion(text='Discuss two causes of a revolution.',solution='Economic and political causes.',topic='Revolutions',kind='theory',difficulty='medium',points=10,source_ids=['m:m1:p1:0'])])
        generated=generate_automatic(service,result,[],[material()],'History')
        self.assertEqual(len(generated.questions),1)
    def test_dual_source_generation_rejects_only_exam_citation(self):
        es=[paper()];ms=[material()];service,client,result=self.service_and_result(es,ms)
        client.output=MockExam(title='Practice',instructions='Answer all.',duration_minutes=60,questions=[MockQuestion(text='Discuss two causes of a revolution.',solution='Economic and political causes.',topic='Revolutions',kind='theory',difficulty='medium',points=10,source_ids=['abc123:1'])])
        with self.assertRaisesRegex(LLMError,'evidence'): generate_automatic(service,result,es,ms,'History')
    def test_fingerprint_changes_on_date_text_and_topic_edits(self):
        e=paper();before=fingerprint([e],[]);e.date='2025-02-01'
        self.assertNotEqual(before,fingerprint([e],[]));before=fingerprint([e],[]);e.questions[0].topics=['Changed']
        self.assertNotEqual(before,fingerprint([e],[]))
    def test_count_modal_tie_uses_latest(self):
        e=paper();e.date='2024-01-01'
        latest=e.model_copy(deep=True);latest.id='latest';latest.date='2025-01-01';latest.questions.append(latest.questions[0].model_copy())
        self.assertEqual(expected_count([e,latest]),2)

class CallCalendarTests(unittest.TestCase):
    def test_five_call_schedule(self):
        self.assertEqual(next_call(date(2026,11,6)),(2027,1))
        self.assertEqual(next_call(date(2026,1,6)),(2026,2))
    def test_same_february_not_general_frequency(self):
        es=[dated(f'{y}-02-10',['February topic']) for y in range(2020,2026)]
        es += [dated(f'{y}-06-10',['Summer topic']) for y in range(2020,2026)]
        rows={r['Topic']:r for r in call_insights(es,2026,2)['rows']}
        self.assertEqual(rows['February topic']['Same-call frequency %'],100)
        self.assertEqual(rows['Summer topic']['Same-call frequency %'],0)
        self.assertGreater(rows['February topic']['Experimental priority'],rows['Summer topic']['Experimental priority'])
    def test_same_call_multiple_dates_are_grouped(self):
        bins,_=bins_for([dated('2024-02-13',['A']),dated('2024-02-26',['B'])],2025,2)
        self.assertEqual(len(bins),1);self.assertEqual(bins[(2024,2)]['topics'],{'A','B'})
    def test_missing_years_are_unknown_not_absent(self):
        es=[dated('2020-02-10',['A']),dated('2022-02-10',['A'])]
        row=call_insights(es,2024,2)['rows'][0]
        self.assertEqual(row['Same-call years'],2);self.assertEqual(row['Same-call frequency %'],100)
        self.assertFalse(row['Alternating years'])
    def test_alternating_years_within_same_call(self):
        es=[dated(f'{y}-02-10',['A'] if y%2 else ['B']) for y in range(2019,2025)]
        rows=call_insights(es,2025,2)['rows']
        self.assertTrue(all(r['Alternating years'] for r in rows))
    def test_january_to_february_pairs(self):
        es=[]
        for y in range(2020,2024):
            es += [dated(f'{y}-01-20',['A']),dated(f'{y}-02-20',['A'])]
        es.append(dated('2024-01-20',['A']))
        row=call_insights(es,2024,2)['rows'][0]
        self.assertEqual(row['Matching historical pairs'],4)
        self.assertEqual(row['Conditional frequency %'],100)
        self.assertTrue(row['Topic in preceding partner call'])
    def test_target_and_future_papers_do_not_enter_scores(self):
        es=[dated('2023-02-10',['Past']),dated('2024-02-10',['Held out']),dated('2025-02-10',['Future'])]
        rows=call_insights(es,2024,2)['rows']
        self.assertEqual([r['Topic'] for r in rows],['Past'])
    def test_as_of_cutoff_excludes_future_even_before_target(self):
        es=[dated('2025-02-10',['Past']),dated('2026-06-10',['Future'])]
        rows=call_insights(es,2027,1,date(2026,1,1))['rows']
        self.assertEqual([r['Topic'] for r in rows],['Past'])
    def test_unknown_dates_and_unclassified_exams_excluded(self):
        es=[paper(),dated('2024-04-10',['A']),dated('2024-02-10',['Unclassified'])]
        result=call_insights(es,2025,2)
        self.assertEqual(result['observed_calls'],0);self.assertEqual(len(result['excluded']),3)
    def test_backtest_previous_calls_only(self):
        es=[dated(f'{y}-02-10',['Known']) for y in range(2019,2024)]
        es.append(dated('2024-02-10',['Unseen']))
        trials=call_backtest(es,1)
        self.assertEqual(trials[-1]['Timeline recall'],0)
    def test_partner_call_missing_is_unknown(self):
        es=[dated(f'{y}-02-10',['A']) for y in range(2020,2025)]
        row=call_insights(es,2025,2)['rows'][0]
        self.assertFalse(row['Previous partner call available'])
        self.assertIsNone(row['Topic in preceding partner call'])
        self.assertEqual(row['Matching historical pairs'],0)
    def test_missing_year_breaks_same_call_alternation(self):
        es=[dated(f'{y}-02-10',['A'] if y%2 else ['B']) for y in [2018,2019,2020,2022,2023,2024]]
        self.assertFalse(any(r['Alternating years'] for r in call_insights(es,2025,2)['rows']))
