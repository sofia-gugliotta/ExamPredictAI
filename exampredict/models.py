from typing import Literal
from pydantic import BaseModel, Field

Kind = Literal['theory', 'technical', 'numerical', 'multiple_choice', 'other']

class Question(BaseModel):
    id: str
    number: str
    text: str = Field(min_length=1)
    solution: str = ''
    solution_status: Literal['present', 'missing', 'placeholder'] = 'missing'
    topics: list[str] = Field(default_factory=list)
    kind: Kind = 'other'
    points: float | None = None
    page_start: int = 1
    page_end: int = 1
    needs_review: bool = True
    review_notes: str = ''
    review_origin: str = 'pending'

class Exam(BaseModel):
    id: str
    filename: str
    course: str
    date: str | None = None
    pages: list[str]
    questions: list[Question]
    warnings: list[str] = Field(default_factory=list)
    method: str = 'local heuristic'
    session: str = ''

class ExtractedQuestions(BaseModel):
    questions: list[Question]

class MockQuestion(BaseModel):
    text: str = Field(min_length=1)
    solution: str = Field(min_length=1)
    topic: str
    kind: Kind
    difficulty: Literal['easy', 'medium', 'hard']
    points: int = Field(ge=1, le=100)
    source_ids: list[str]

class MockExam(BaseModel):
    title: str
    instructions: str
    duration_minutes: int = Field(ge=10, le=300)
    questions: list[MockQuestion]

class MaterialChunk(BaseModel):
    id: str
    page: int
    text: str
    topics: list[str] = Field(default_factory=list)

class Material(BaseModel):
    id: str
    filename: str
    course: str
    category: Literal['slides', 'notes', 'handout'] = 'slides'
    pages: list[str]
    chunks: list[MaterialChunk]
    warnings: list[str] = Field(default_factory=list)

class CourseTopic(BaseModel):
    name: str = Field(min_length=1)
    keywords: list[str]
    description: str = ''
    source_ids: list[str] = Field(default_factory=list)

class CourseOutline(BaseModel):
    topics: list[CourseTopic]
