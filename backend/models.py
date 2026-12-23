from typing import Literal
from pydantic import BaseModel, Field, model_validator

Difficulty = Literal["Beginner", "Intermediate", "Advanced"]


# --- Agent Verification & Telemetry Models ---
class QuestionVerification(BaseModel):
    question_index: int
    passed: bool
    factual_grounding: int = Field(..., ge=1, le=5)
    ambiguity_score: int = Field(..., ge=1, le=5)
    distractor_quality: int = Field(..., ge=1, le=5)
    answer_leakage: bool
    issues: list[str] = Field(default_factory=list)


class VerificationReport(BaseModel):
    evaluations: list[QuestionVerification]


class AgentStepLog(BaseModel):
    step: str
    status: str
    latency_ms: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    summary: str


class AgentTrace(BaseModel):
    pipeline: str = "generate -> verify -> regenerate"
    initial_passed: int
    initial_total: int
    regenerated_count: int
    final_passed: int
    total_latency_ms: int
    total_input_tokens: int
    total_output_tokens: int
    estimated_cost_usd: float
    flagged_issues: list[str] = Field(default_factory=list)
    steps: list[AgentStepLog] = Field(default_factory=list)


# --- Quiz Models ---
class QuizRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=150)
    num_questions: int = Field(default=5, ge=1, le=15)
    difficulty: Difficulty = "Beginner"


class CourseQuizRequest(BaseModel):
    num_questions: int = Field(default=5, ge=1, le=15)


class QuizQuestion(BaseModel):
    question: str
    options: list[str]
    correct_answer: str
    explanation: str
    source_page: int | None = None
    source_chunk_id: str | None = None
    source_quote: str | None = None

    @model_validator(mode="after")
    def validate_options_and_answer(self) -> "QuizQuestion":
        if len(self.options) != 4:
            raise ValueError("Each question must have exactly 4 options.")
        if self.correct_answer not in self.options:
            raise ValueError("correct_answer must match one of the 4 options.")
        return self


class RAGQuizQuestion(BaseModel):
    question: str
    options: list[str]
    correct_answer: str
    explanation: str
    source_page: int
    source_chunk_id: str
    source_quote: str

    @model_validator(mode="after")
    def validate_options_and_answer(self) -> "RAGQuizQuestion":
        if len(self.options) != 4:
            raise ValueError("Each question must have exactly 4 options.")
        if self.correct_answer not in self.options:
            raise ValueError("correct_answer must match one of the 4 options.")
        return self


class RegeneratedTopicQuestions(BaseModel):
    questions: list[QuizQuestion]


class RegeneratedRAGQuestions(BaseModel):
    questions: list[RAGQuizQuestion]


class Quiz(BaseModel):
    topic: str
    title: str
    difficulty: str = "Beginner"
    estimated_minutes: int = 10
    source_doc_id: str | None = None
    source_doc_title: str | None = None
    agent_trace: AgentTrace | None = None
    questions: list[QuizQuestion]


class RAGQuiz(BaseModel):
    topic: str
    title: str
    difficulty: str = "Beginner"
    estimated_minutes: int = 10
    questions: list[RAGQuizQuestion]


class SavedQuiz(Quiz):
    id: str
    created_at: str


# --- Course Models ---
class CourseRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=150)
    num_modules: int = Field(default=4, ge=1, le=8)
    difficulty: Difficulty = "Beginner"


class Lesson(BaseModel):
    title: str
    summary: str
    content: str


class CourseModule(BaseModel):
    module_number: int
    title: str
    lessons: list[Lesson]


class Course(BaseModel):
    topic: str
    title: str
    description: str
    difficulty: str = "Beginner"
    estimated_minutes: int = 30
    source_doc_id: str | None = None
    source_doc_title: str | None = None
    modules: list[CourseModule]


class SavedCourse(Course):
    id: str
    created_at: str


# --- Document / RAG Models ---
class SavedDocument(BaseModel):
    id: str
    filename: str
    title: str
    page_count: int
    chunk_count: int
    created_at: str


class DocumentQuizRequest(BaseModel):
    focus_topic: str = Field(default="", max_length=150)
    num_questions: int = Field(default=5, ge=1, le=15)
    difficulty: Difficulty = "Beginner"


class DocumentCourseRequest(BaseModel):
    focus_topic: str = Field(default="", max_length=150)
    num_modules: int = Field(default=3, ge=1, le=6)
    difficulty: Difficulty = "Beginner"