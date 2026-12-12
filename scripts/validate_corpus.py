"""Run from project root: python scripts/validate_corpus.py"""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from exampredict.extraction import extract_pdf
from exampredict.analysis import local_analysis
from exampredict.review import triage

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = {
    'Complexity and recurrences':['complexity','recurrence','asymptotic'],
    'Trees':['tree','BST','heap'],
    'Hash tables':['hash','hashing'],
    'Graphs':['graph','Kruskal','DFS','BFS'],
    'Programming':['function','program','implement'],
    'Combinatorial search':['backtracking','combinations','permutations','minimum number']}

def main():
    rows=[]
    for path in sorted((ROOT/'data/corpus').glob('*.pdf')):
        e=local_analysis(extract_pdf(path.read_bytes(),path.name,'Algorithms and Data Structures'),TAXONOMY)
        rows.append({'file':e.filename,'sha256':e.id,'pages':len(e.pages),'characters':sum(map(len,e.pages)),
                     'questions':len(e.questions),'solutions_present':sum(q.solution_status=='present' for q in e.questions),
                     'solutions_placeholder':sum(q.solution_status=='placeholder' for q in e.questions),
                     'solutions_missing':sum(q.solution_status=='missing' for q in e.questions),
                     'question_numbers':[q.number for q in e.questions],'all_require_review':all(q.needs_review for q in e.questions),
                     'warnings':e.warnings})
    triage_rows=[]
    for path in sorted((ROOT/'data/corpus').glob('*.pdf')):
        e=triage(local_analysis(extract_pdf(path.read_bytes(),path.name,'Algorithms and Data Structures'),TAXONOMY))
        triage_rows.append({'file':e.filename,'automatic_usable':sum(not q.needs_review for q in e.questions),'flagged':sum(q.needs_review for q in e.questions)})
    report={'triage_v2':triage_rows,'expected_from_source_chat':16,'accessible_and_tested':len(rows),
            'missing_attachments':16-len(rows),'live_llm_tested':False,
            'limits':'Automated structural checks, not a semantic accuracy evaluation. No API key used. Diagrams are not extracted.',
            'files':rows}
    (ROOT/'data/corpus_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
if __name__=='__main__':
    main()
