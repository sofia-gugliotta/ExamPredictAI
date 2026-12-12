import hashlib
import re
from datetime import datetime
from io import BytesIO
from pypdf import PdfReader
from .models import Exam, Question

MAX_BYTES = 25 * 1024 * 1024
MAX_PAGES = 150
HEADER = re.compile(r'(?im)^\s*(?:exercise|question|problem|esercizio|domanda|quesito)\s+(\d+)([^\n]*)')
ANSWER = re.compile(r'(?im)^\s*(?:solution|soluzione|answer|risposta|response)\s*:?\s*(?:\n|$)')
PLACEHOLDER = re.compile(r'to be done|da svolgere|teacher.s overhead|not provided', re.I)

def extract_pdf(data: bytes, filename: str, course: str) -> Exam:
    if not data or len(data) > MAX_BYTES:
        raise ValueError('PDF empty or larger than 25 MB.')
    if not data.lstrip().startswith(b'%PDF-'):
        raise ValueError('The file is not a PDF.')
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(''):
            raise ValueError('Password-protected PDF: upload an unlocked copy.')
        if not len(reader.pages):
            raise ValueError('PDF contains no pages.')
        if len(reader.pages) > MAX_PAGES:
            raise ValueError('Maximum 150 pages per PDF.')
        pages = [(p.extract_text() or '').strip() for p in reader.pages]
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError('Unable to read this PDF. It may be damaged or encrypted.') from exc
    doc_id = hashlib.sha256(data).hexdigest()
    warnings = ['Text-only extraction: formulas, tables, code spacing and diagrams may be lost. Review against the source PDF.']
    for i, page in enumerate(pages, 1):
        if len(page) < 40:
            warnings.append(f'Page {i}: little/no text. OCR is required for scanned pages; OCR is not included.')
    text = '\n'.join(pages)
    starts, offset = [], 0
    for page in pages:
        starts.append(offset)
        offset += len(page) + 1
    def page_of(pos):
        return max((i+1 for i, start in enumerate(starts) if start <= pos), default=1)
    matches = list(HEADER.finditer(text))
    questions = []
    for i, match in enumerate(matches):
        end = matches[i+1].start() if i+1 < len(matches) else len(text)
        block = text[match.end():end].strip()
        answer = ANSWER.search(block)
        body = block[:answer.start()].strip() if answer else block
        solution = block[answer.end():].strip() if answer else ''
        points = re.search(r'(\d+(?:[.,]\d+)?)\s*(?:points?|punti)', match.group(2), re.I)
        if not body:
            continue
        q = Question(id=f'{doc_id[:12]}:{i+1}', number=match.group(1), text=body,
                     solution=solution, solution_status=('placeholder' if PLACEHOLDER.search(solution) else 'present') if solution else 'missing',
                     points=float(points.group(1).replace(',', '.')) if points else None,
                     page_start=page_of(match.start()), page_end=page_of(max(match.start(), end-1)),
                     review_notes='Automatic split. Check diagrams, formulas, boundaries and solution completeness.')
        questions.append(q)
    if not matches:
        warnings.append('No supported question headings found. Use LLM extraction or paste/edit questions from the raw pages.')
    date = None
    found = re.search(r'(20\d{2})(\d{2})(\d{2})', filename)
    if found:
        try:
            date = datetime.strptime(''.join(found.groups()), '%Y%m%d').date().isoformat()
        except ValueError:
            pass
    return Exam(id=doc_id, filename=filename, course=course.strip() or 'Untitled course', date=date,
                pages=pages, questions=questions, warnings=warnings)
