"""Triage detects common extraction risks; it is not semantic certification."""
import re
from .extraction import PLACEHOLDER

VISUAL = re.compile(r'following\s+(?:directed\s+|undirected\s+|weighted\s+|unweighted\s+)*(?:graph|figure|diagram|tree)|shown\s+(?:below|above)|figure\s*\d|seguente\s+(?:grafo|figura|diagramma)|grafico\s+seguente',re.I)

def issues(question, exam):
    found=[]
    if len(question.text.strip())<45:
        found.append('Testo molto breve o incompleto')
    if VISUAL.search(question.text) and not re.search(r'(?:edges?\s*[:=]|adjacency\s+(?:matrix|list)\s*[:=]|archi\s*[:=])',question.text,re.I):
        found.append('Possibile figura/grafo non incluso nel testo')
    if '\ufffd' in question.text or question.text.count('�'):
        found.append('Caratteri non riconosciuti')
    pages=exam.pages[max(0,question.page_start-1):question.page_end]
    if not pages or any(len(p.strip())<40 for p in pages):
        found.append('Pagina poco leggibile: possibile scansione')
    if question.solution_status!='present' or PLACEHOLDER.search(question.solution):
        found.append('Soluzione originale assente o incompleta (non blocca la pratica)')
    return found

def triage(exam):
    for q in exam.questions:
        flags=issues(q,exam)
        # Preserve explicit human approvals. Old imports have no review_origin field.
        if q.review_origin=='manual':
            continue
        q.needs_review=any(not f.startswith('Soluzione originale') for f in flags)
        q.review_origin='flagged' if q.needs_review else 'automatic'
        q.review_notes='; '.join(flags) if flags else 'Nessuna anomalia rilevata automaticamente. Non è una verifica di correttezza.'
    return exam
