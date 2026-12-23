from typing import Literal
from pydantic import BaseModel, Field, model_validator

Difficulty = Literal["Beginner", "Intermediate", "Advanced"]
QuizDifficultyInput = Literal["Beginner", "Intermediate", "Advanced", "Adaptive"]


# --- Auth Models ---
class SignUpRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=150)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    password: str = Field(..., min_length=1, max_length=128)


class AuthUser(BaseModel):
    id: str
    name: str
    email: str


class AuthResponse(BaseModel):
    token: str
    user: AuthUser


# --- Adaptive Bandit & Progress Models ---
class BanditDecision(BaseModel):
    context: str
    chosen_difficulty: Difficulty
    sampled_scores: dict[str, float]
    reason: str


class BanditArmStats(BaseModel):
    arm: Difficulty
    alpha: float
    beta: float
    expected_reward: float


class BanditRecommendation(BaseModel):
    learner_id: str
    topic: str
    context: str
    topic_avg_percent: float | None = None
    topic_attempts: int
    recommended_difficulty: Difficulty
    sampled_scores: dict[str, float]
    posteriors: list[BanditArmStats]
    reason: str


class AttemptCreate(BaseModel):
    learner_id: str = Field(default="guest", min_length=1, max_length=120)
    quiz_id: str
    quiz_title: str
    topic: str
    difficulty: Difficulty = "Beginner"
    score: int = Field(..., ge=0)
    total: int = Field(..., ge=1)
    percent: int = Field(..., ge=0, le=100)
    context_used: str | None = None


class AttemptResponse(BaseModel):
    id: str
    learner_id: str
    quiz_id: str
    quiz_title: str
    topic: str
    difficulty: str
    score: int
    total: int
    percent: int
    reward: float
    context_used: str
    taken_at: str


class TopicMastery(BaseModel):
    topic: str
    attempts_count: int
    avg_percent: float
    latest_percent: int
    last_difficulty: str
    status: Literal["Weak", "Developing", "Mastered"]


class ProgressSummary(BaseModel):
    learner_id: str
    total_attempts: int
    avg_percent: float
    weak_topics: list[str]
    topic_mastery: list[TopicMastery]
    recent_attempts: list[AttemptResponse]
    bandit_context: str
    bandit_posteriors: list[BanditArmStats]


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
    difficulty: QuizDifficultyInput = "Beginner"
    learner_id: str = Field(default="guest", max_length=120)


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


class DraftQuiz(BaseModel):
    topic: str
    title: str
    difficulty: str = "Beginner"
    estimated_minutes: int = 10
    questions: list[QuizQuestion]


class Quiz(BaseModel):
    topic: str
    title: str
    difficulty: str = "Beginner"
    estimated_minutes: int = 10
    source_doc_id: str | None = None
    source_doc_title: str | None = None
    agent_trace: AgentTrace | None = None
    bandit_decision: BanditDecision | None = None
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
    difficulty: QuizDifficultyInput = "Beginner"
    learner_id: str = Field(default="guest", max_length=120)


class DocumentCourseRequest(BaseModel):
    focus_topic: str = Field(default="", max_length=150)
    num_modules: int = Field(default=3, ge=1, le=6)
    difficulty: Difficulty = "Beginner"