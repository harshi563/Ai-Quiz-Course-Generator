import os
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.agent import run_quiz_agent
from backend.bandit import (
    analyze_topic_mastery,
    compute_zpd_reward,
    determine_context,
    get_context_posteriors,
    thompson_select_difficulty,
    update_bandit_contexts,
)
from backend.db import (
    DatabaseError,
    delete_course,
    delete_document,
    delete_quiz,
    get_all_courses,
    get_all_documents,
    get_all_quizzes,
    get_attempts_by_learner,
    get_bandit_state,
    get_chunks_by_doc_id,
    get_course_by_id,
    get_document_by_id,
    save_attempt,
    save_bandit_state,
    save_course,
    save_document_with_chunks,
    save_quiz,
)
from backend.llm import (
    AIServiceError,
    generate_course,
    generate_course_from_rag,
)
from backend.models import (
    AttemptCreate,
    AttemptResponse,
    BanditRecommendation,
    CourseQuizRequest,
    CourseRequest,
    DocumentCourseRequest,
    DocumentQuizRequest,
    ProgressSummary,
    QuizRequest,
    SavedCourse,
    SavedDocument,
    SavedQuiz,
)
from backend.rag import (
    RAGError,
    embed_document_chunks,
    extract_pdf_chunks,
    retrieve_relevant_chunks,
)
from backend.security import rate_limiter

load_dotenv()

AI_RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_AI_PER_MIN", "15"))
UPLOAD_RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_UPLOAD_PER_MIN", "8"))

app = FastAPI(
    title="LearnBridge — AI Quiz and Course Generator API",
    description="Generates multiple-choice quizzes and structured courses using Google Gemini and saves them to MongoDB.",
    version="1.0.0",
)

cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.get("/")
def read_root():
    return {"message": "LearnBridge API is running!"}


@app.post("/generate-quiz", response_model=SavedQuiz)
def create_quiz(request: QuizRequest, http_request: Request):
    rate_limiter.check(
        http_request, bucket="ai_gen", max_requests=AI_RATE_LIMIT_PER_MIN
    )
    try:
        bandit_decision = None
        chosen_difficulty = request.difficulty
        if request.difficulty == "Adaptive":
            attempts = get_attempts_by_learner(request.learner_id)
            bandit_state = get_bandit_state(request.learner_id)
            decision, _, _, _ = thompson_select_difficulty(
                bandit_state=bandit_state,
                attempts=attempts,
                topic=request.topic,
            )
            chosen_difficulty = decision.chosen_difficulty
            bandit_decision = decision

        quiz = run_quiz_agent(
            mode="topic",
            topic=request.topic,
            num_questions=request.num_questions,
            difficulty=chosen_difficulty,
        )
        quiz.bandit_decision = bandit_decision
        return save_quiz(quiz.model_dump())
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/generate-course", response_model=SavedCourse)
def create_course(request: CourseRequest, http_request: Request):
    rate_limiter.check(
        http_request, bucket="ai_gen", max_requests=AI_RATE_LIMIT_PER_MIN
    )
    try:
        course = generate_course(
            topic=request.topic,
            num_modules=request.num_modules,
            difficulty=request.difficulty,
        )
        return save_course(course.model_dump())
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/courses/{course_id}/generate-quiz", response_model=SavedQuiz)
def create_quiz_from_course(
    course_id: str, request: CourseQuizRequest, http_request: Request
):
    rate_limiter.check(
        http_request, bucket="ai_gen", max_requests=AI_RATE_LIMIT_PER_MIN
    )
    try:
        course = get_course_by_id(course_id)
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        quiz = run_quiz_agent(
            mode="course",
            course=course,
            num_questions=request.num_questions,
        )
        return save_quiz(quiz.model_dump())
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/quizzes", response_model=list[SavedQuiz])
def list_quizzes():
    try:
        return get_all_quizzes()
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.delete("/quizzes/{quiz_id}")
def remove_quiz(quiz_id: str):
    try:
        if not delete_quiz(quiz_id):
            raise HTTPException(status_code=404, detail="Quiz not found")
        return {"deleted": True}
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/courses", response_model=list[SavedCourse])
def list_courses():
    try:
        return get_all_courses()
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.delete("/courses/{course_id}")
def remove_course(course_id: str):
    try:
        if not delete_course(course_id):
            raise HTTPException(status_code=404, detail="Course not found")
        return {"deleted": True}
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


# --- PDF Upload & Hybrid RAG Routes ---
@app.post("/documents/upload", response_model=SavedDocument)
def upload_document(http_request: Request, file: UploadFile = File(...)):
    rate_limiter.check(
        http_request, bucket="pdf_upload", max_requests=UPLOAD_RATE_LIMIT_PER_MIN
    )
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a valid .pdf file.")

    try:
        file_bytes = file.file.read()
        title, page_count, raw_chunks = extract_pdf_chunks(file_bytes, file.filename)
        embedded_chunks = embed_document_chunks(raw_chunks)
        return save_document_with_chunks(
            filename=file.filename,
            title=title,
            page_count=page_count,
            chunks=embedded_chunks,
        )
    except RAGError as exc:
        msg = str(exc)
        status = 502 if ("embed" in msg.lower() or "gemini" in msg.lower()) else 400
        raise HTTPException(status_code=status, detail=msg) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/documents", response_model=list[SavedDocument])
def list_documents():
    try:
        return get_all_documents()
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.delete("/documents/{doc_id}")
def remove_document(doc_id: str):
    try:
        if not delete_document(doc_id):
            raise HTTPException(status_code=404, detail="Document not found")
        return {"deleted": True}
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/documents/{doc_id}/generate-quiz", response_model=SavedQuiz)
def create_quiz_from_document(
    doc_id: str, request: DocumentQuizRequest, http_request: Request
):
    rate_limiter.check(
        http_request, bucket="ai_gen", max_requests=AI_RATE_LIMIT_PER_MIN
    )
    try:
        doc = get_document_by_id(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        chunks = get_chunks_by_doc_id(doc_id)
        if not chunks:
            raise HTTPException(
                status_code=404, detail="No indexed passages found for this document."
            )

        bandit_decision = None
        chosen_difficulty = request.difficulty
        topic_for_bandit = request.focus_topic.strip() or doc["title"]
        if request.difficulty == "Adaptive":
            attempts = get_attempts_by_learner(request.learner_id)
            bandit_state = get_bandit_state(request.learner_id)
            decision, _, _, _ = thompson_select_difficulty(
                bandit_state=bandit_state,
                attempts=attempts,
                topic=topic_for_bandit,
            )
            chosen_difficulty = decision.chosen_difficulty
            bandit_decision = decision

        relevant_chunks = retrieve_relevant_chunks(
            chunks=chunks,
            query=request.focus_topic,
            top_k=min(10, len(chunks)),
        )
        quiz = run_quiz_agent(
            mode="rag",
            doc_id=doc_id,
            doc_title=doc["title"],
            chunks=relevant_chunks,
            num_questions=request.num_questions,
            difficulty=chosen_difficulty,
            focus_topic=request.focus_topic,
        )
        quiz.bandit_decision = bandit_decision
        return save_quiz(quiz.model_dump())
    except RAGError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/documents/{doc_id}/generate-course", response_model=SavedCourse)
def create_course_from_document(
    doc_id: str, request: DocumentCourseRequest, http_request: Request
):
    rate_limiter.check(
        http_request, bucket="ai_gen", max_requests=AI_RATE_LIMIT_PER_MIN
    )
    try:
        doc = get_document_by_id(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        chunks = get_chunks_by_doc_id(doc_id)
        if not chunks:
            raise HTTPException(
                status_code=404, detail="No indexed passages found for this document."
            )

        relevant_chunks = retrieve_relevant_chunks(
            chunks=chunks,
            query=request.focus_topic,
            top_k=min(12, len(chunks)),
        )
        course = generate_course_from_rag(
            doc_id=doc_id,
            doc_title=doc["title"],
            chunks=relevant_chunks,
            num_modules=request.num_modules,
            difficulty=request.difficulty,
            focus_topic=request.focus_topic,
        )
        return save_course(course.model_dump())
    except RAGError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


# --- Adaptive Learning & Contextual Bandit Routes ---
@app.get("/bandit/recommend", response_model=BanditRecommendation)
def recommend_difficulty(learner_id: str = "guest", topic: str = ""):
    try:
        attempts = get_attempts_by_learner(learner_id)
        bandit_state = get_bandit_state(learner_id)
        decision, topic_avg, count, posteriors = thompson_select_difficulty(
            bandit_state=bandit_state,
            attempts=attempts,
            topic=topic,
        )
        return BanditRecommendation(
            learner_id=learner_id,
            topic=topic,
            context=decision.context,
            topic_avg_percent=topic_avg,
            topic_attempts=count,
            recommended_difficulty=decision.chosen_difficulty,
            sampled_scores=decision.sampled_scores,
            posteriors=posteriors,
            reason=decision.reason,
        )
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/progress/attempts", response_model=AttemptResponse)
def log_quiz_attempt(request: AttemptCreate):
    try:
        prev_attempts = get_attempts_by_learner(request.learner_id)
        context_used = request.context_used or determine_context(
            prev_attempts, topic=request.topic
        )[0]
        reward = compute_zpd_reward(request.difficulty, request.percent)

        saved = save_attempt(
            {
                "learner_id": request.learner_id,
                "quiz_id": request.quiz_id,
                "quiz_title": request.quiz_title,
                "topic": request.topic,
                "difficulty": request.difficulty,
                "score": request.score,
                "total": request.total,
                "percent": request.percent,
                "reward": reward,
                "context_used": context_used,
            }
        )

        bandit_state = get_bandit_state(request.learner_id)
        updated_contexts = update_bandit_contexts(
            bandit_state=bandit_state,
            context=context_used,
            difficulty=request.difficulty,
            reward=reward,
        )
        save_bandit_state(request.learner_id, updated_contexts)
        return saved
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/progress/{learner_id}", response_model=ProgressSummary)
def get_learner_progress(learner_id: str):
    try:
        attempts = get_attempts_by_learner(learner_id)
        bandit_state = get_bandit_state(learner_id)
        topic_mastery, weak_topics = analyze_topic_mastery(attempts)
        bandit_context, _, _ = determine_context(attempts, topic="")
        posteriors = get_context_posteriors(bandit_state, bandit_context)

        avg_pct = (
            round(
                sum(a.get("percent", 0) for a in attempts) / len(attempts), 1
            )
            if attempts
            else 0.0
        )

        return ProgressSummary(
            learner_id=learner_id,
            total_attempts=len(attempts),
            avg_percent=avg_pct,
            weak_topics=weak_topics,
            topic_mastery=topic_mastery,
            recent_attempts=[AttemptResponse(**a) for a in attempts[:20]],
            bandit_context=bandit_context,
            bandit_posteriors=posteriors,
        )
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc