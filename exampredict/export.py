import csv
import html
import io
from .models import MockExam

NOTICE = 'Practice material only. Historical frequencies are descriptive, not reliable forecasts. Generated solutions require independent checking.'

def markdown(mock: MockExam, solutions: bool = False) -> str:
    lines = [f'# {mock.title}', NOTICE, f'Duration: {mock.duration_minutes} minutes', mock.instructions]
    for i,q in enumerate(mock.questions, 1):
        lines += [f'## Question {i} ({q.points} points)', f'{q.topic} | {q.kind} | {q.difficulty}', q.text]
        if solutions:
            lines += ['### Suggested solution (unverified)', q.solution, 'Style evidence: ' + ', '.join(q.source_ids)]
    return '\n\n'.join(lines)

def printable_html(mock, solutions=False):
    text = html.escape(markdown(mock, solutions))
    return '<!doctype html><html><head><meta charset="utf-8"><title>Practice exam</title><style>body{max-width:850px;margin:40px auto;font:16px/1.6 system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere}@media print{body{margin:0}}</style></head><body><pre>' + text + '</pre></body></html>'

def corpus_csv(exams):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(['course','file','date','id','type','topics','points','page_start','page_end','question','solution','solution_status','needs_review'])
    def safe(v):
        s = str(v if v is not None else '')
        return "'" + s if s.lstrip().startswith(('=','+','-','@')) else s
    for e in exams:
        for q in e.questions:
            writer.writerow([safe(x) for x in [e.course,e.filename,e.date,q.id,q.kind,'; '.join(q.topics),q.points,q.page_start,q.page_end,q.text,q.solution,q.solution_status,q.needs_review]])
    return out.getvalue()
