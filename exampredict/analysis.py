import re
from collections import Counter
from .models import Exam

STOP = set('the a an and or of to in is for with that this following given using report please function value values all into from as at by it its be are on write indicate solution question exercise each one single no other symbols must included response example format'.split())

def classify(text: str) -> str:
    t = text.lower()
    if re.search(r'correct statements|multiple.choice|true.{0,5}false|scelta multipla', t):
        return 'multiple_choice'
    if re.search(r'program|code|function|implement|algorithm|pseudocode|codice', t):
        return 'technical'
    if re.search(r'calculate|compute|find|convert|equation|calcola|numerical', t):
        return 'numerical'
    if re.search(r'explain|define|prove|discuss|describe|dimostr|spiega|defini', t):
        return 'theory'
    return 'other'

def local_analysis(exam: Exam, taxonomy: dict[str, list[str]] | None = None) -> Exam:
    """Optional course-specific keywords; default uses generic frequent lexical terms."""
    for q in exam.questions:
        q.kind = classify(q.text)
        t = q.text.lower()
        if taxonomy:
            q.topics = [topic for topic, terms in taxonomy.items()
                        if any(re.search(r'(?<!\w)' + re.escape(term.lower()) + r'(?!\w)', t) for term in terms)] or ['Unclassified']
        else:
            words = [w for w in re.findall(r'[^\W\d_]{4,}', t) if w not in STOP]
            q.topics = [w for w, _ in Counter(words).most_common(2)] or ['Unclassified']
    return exam

def deduplicate(exams: list[Exam]) -> list[Exam]:
    unique = {}
    for exam in exams:
        unique.setdefault(exam.id, exam)
    return list(unique.values())

def frequencies(exams: list[Exam]) -> tuple[list[dict], list[dict]]:
    exams = deduplicate(exams)
    topics, question_counts, kinds = Counter(), Counter(), Counter()
    for exam in exams:
        topics.update({topic for q in exam.questions for topic in set(q.topics)})
        for q in exam.questions:
            question_counts.update(set(q.topics))
            kinds[q.kind] += 1
    return ([{'topic': t, 'exams': n, 'exam_percent': round(100*n/len(exams), 1),
              'questions': question_counts[t]} for t, n in topics.most_common()],
            [{'type': t, 'questions': n} for t, n in kinds.most_common()])
