import os
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.agent import run_quiz_agent
from backend.auth import (
    create_access_token,
    decode_access_token,
    extract_bearer_token,
    get_optional_user,
    hash_password,
    require_authenticated_user,
    resolve_guest_id,
    verify_password,
)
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
    create_user,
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
    get_quiz_by_id,
    get_user_by_email,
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
    AuthResponse,
    AuthUser,
    BanditRecommendation,
    CourseQuizRequest,
    CourseRequest,
    DocumentCourseRequest,
    DocumentQuizRequest,
    LoginRequest,
    ProgressSummary,
    QuizRequest,
    SavedCourse,
    SavedDocument,
    SavedQuiz,
    SignUpRequest,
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
AUTH_RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_AUTH_PER_MIN", "10"))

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


def _resolve_learner_id(http_request: Request) -> str:
    """Uses verified JWT email when logged in; otherwise uses per-browser guest:<id>."""
    claims = get_optional_user(http_request)
    if claims and claims.get("email"):
        return str(claims["email"])
    return resolve_guest_id(http_request)


@app.get("/")
def read_root():
    return {"message": "LearnBridge API is running!"}


# --- Encrypted Auth Routes (bcrypt + JWT) ---
@app.post("/auth/signup", response_model=AuthResponse)
def signup(request: SignUpRequest, http_request: Request):
    rate_limiter.check(
        http_request, bucket="auth", max_requests=AUTH_RATE_LIMIT_PER_MIN
    )
    clean_email = request.email.strip().lower()
    if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise HTTPException(
            status_code=400, detail="Please enter a valid email address."
        )

    try:
        pw_hash = hash_password(request.password)
        created = create_user(
            name=request.name, email=clean_email, password_hash=pw_hash
        )
        if created is None:
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists. Please log in.",
            )

        token = create_access_token(
            user_id=created["id"],
            email=created["email"],
            name=created["name"],
        )
        return AuthResponse(
            token=token,
            user=AuthUser(
                id=created["id"], name=created["name"], email=created["email"]
            ),
        )
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/auth/login", response_model=AuthResponse)
def login(request: LoginRequest, http_request: Request):
    rate_limiter.check(
        http_request, bucket="auth", max_requests=AUTH_RATE_LIMIT_PER_MIN
    )
    try:
        user = get_user_by_email(request.email)
        if not user or not verify_password(
            request.password, user.get("password_hash", "")
        ):
            raise HTTPException(
                status_code=401, detail="Invalid email or password."
            )

        token = create_access_token(
            user_id=user["id"], email=user["email"], name=user["name"]
        )
        return AuthResponse(
            token=token,
            user=AuthUser(
                id=user["id"], name=user["name"], email=user["email"]
            ),
        )
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/auth/me", response_model=AuthUser)
def get_me(http_request: Request):
    token = extract_bearer_token(http_request)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    claims = decode_access_token(token)
    return AuthUser(
        id=str(claims["sub"]),
        name=str(claims["name"]),
        email=str(claims["email"]),
    )


@app.post("/generate-quiz", response_model=SavedQuiz)
def create_quiz(request: QuizRequest, http_request: Request):
    rate_limiter.check(
        http_request, bucket="ai_gen", max_requests=AI_RATE_LIMIT_PER_MIN
    )
    try:
        learner_id = _resolve_learner_id(http_request)
        bandit_decision = None
        chosen_difficulty = request.difficulty
        if request.difficulty == "Adaptive":
            attempts = get_attempts_by_learner(learner_id)
            bandit_state = get_bandit_state(learner_id)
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
        payload = quiz.model_dump()
        payload["owner_id"] = learner_id
        payload["is_public"] = False
        return save_quiz(payload)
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
        learner_id = _resolve_learner_id(http_request)
        course = generate_course(
            topic=request.topic,
            num_modules=request.num_modules,
            difficulty=request.difficulty,
        )
        payload = course.model_dump()
        payload["owner_id"] = learner_id
        payload["is_public"] = False
        return save_course(payload)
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
        learner_id = _resolve_learner_id(http_request)
        course = get_course_by_id(course_id)
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        if not course.get("is_public") and course.get("owner_id") != learner_id:
            raise HTTPException(
                status_code=403, detail="You do not have access to this course."
            )

        quiz = run_quiz_agent(
            mode="course",
            course=course,
            num_questions=request.num_questions,
        )
        payload = quiz.model_dump()
        payload["owner_id"] = learner_id
        payload["is_public"] = False
        return save_quiz(payload)
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/quizzes", response_model=list[SavedQuiz])
def list_quizzes(http_request: Request):
    try:
        owner_id = _resolve_learner_id(http_request)
        return get_all_quizzes(owner_id=owner_id)
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.delete("/quizzes/{quiz_id}")
def remove_quiz(quiz_id: str, http_request: Request):
    user = require_authenticated_user(http_request)
    try:
        quiz = get_quiz_by_id(quiz_id)
        if not quiz:
            raise HTTPException(status_code=404, detail="Quiz not found")
        if quiz.get("owner_id") != user["email"]:
            raise HTTPException(
                status_code=403,
                detail="You can only delete quizzes you created.",
            )
        delete_quiz(quiz_id)
        return {"deleted": True}
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/courses", response_model=list[SavedCourse])
def list_courses(http_request: Request):
    try:
        owner_id = _resolve_learner_id(http_request)
        return get_all_courses(owner_id=owner_id)
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.delete("/courses/{course_id}")
def remove_course(course_id: str, http_request: Request):
    user = require_authenticated_user(http_request)
    try:
        course = get_course_by_id(course_id)
        if not course:
            raise HTTPException(status_code=404, detail="Course not found")
        if course.get("owner_id") != user["email"]:
            raise HTTPException(
                status_code=403,
                detail="You can only delete courses you created.",
            )
        delete_course(course_id)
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
        owner_id = _resolve_learner_id(http_request)
        file_bytes = file.file.read()
        title, page_count, raw_chunks = extract_pdf_chunks(file_bytes, file.filename)
        embedded_chunks = embed_document_chunks(raw_chunks)
        return save_document_with_chunks(
            filename=file.filename,
            title=title,
            page_count=page_count,
            chunks=embedded_chunks,
            owner_id=owner_id,
        )
    except RAGError as exc:
        msg = str(exc)
        status = 502 if ("embed" in msg.lower() or "gemini" in msg.lower()) else 400
        raise HTTPException(status_code=status, detail=msg) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/documents", response_model=list[SavedDocument])
def list_documents(http_request: Request):
    try:
        owner_id = _resolve_learner_id(http_request)
        return get_all_documents(owner_id=owner_id)
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.delete("/documents/{doc_id}")
def remove_document(doc_id: str, http_request: Request):
    user = require_authenticated_user(http_request)
    try:
        doc = get_document_by_id(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        if doc.get("owner_id") != user["email"]:
            raise HTTPException(
                status_code=403,
                detail="You can only delete documents you uploaded.",
            )
        delete_document(doc_id)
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
        learner_id = _resolve_learner_id(http_request)
        doc = get_document_by_id(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        if doc.get("owner_id") != learner_id:
            raise HTTPException(
                status_code=403,
                detail="You do not have access to this private document.",
            )

        chunks = get_chunks_by_doc_id(doc_id)
        if not chunks:
            raise HTTPException(
                status_code=404, detail="No indexed passages found for this document."
            )

        bandit_decision = None
        chosen_difficulty = request.difficulty
        topic_for_bandit = request.focus_topic.strip() or doc["title"]
        if request.difficulty == "Adaptive":
            attempts = get_attempts_by_learner(learner_id)
            bandit_state = get_bandit_state(learner_id)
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
        payload = quiz.model_dump()
        payload["owner_id"] = learner_id
        payload["is_public"] = False
        return save_quiz(payload)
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
        learner_id = _resolve_learner_id(http_request)
        doc = get_document_by_id(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        if doc.get("owner_id") != learner_id:
            raise HTTPException(
                status_code=403,
                detail="You do not have access to this private document.",
            )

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
        payload = course.model_dump()
        payload["owner_id"] = learner_id
        payload["is_public"] = False
        return save_course(payload)
    except RAGError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


# --- Adaptive Learning & Contextual Bandit Routes ---
@app.get("/bandit/recommend", response_model=BanditRecommendation)
def recommend_difficulty(
    http_request: Request, learner_id: str = "guest", topic: str = ""
):
    try:
        effective_id = _resolve_learner_id(http_request)
        attempts = get_attempts_by_learner(effective_id)
        bandit_state = get_bandit_state(effective_id)
        decision, topic_avg, count, posteriors = thompson_select_difficulty(
            bandit_state=bandit_state,
            attempts=attempts,
            topic=topic,
        )
        return BanditRecommendation(
            learner_id=effective_id,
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
def log_quiz_attempt(request: AttemptCreate, http_request: Request):
    try:
        effective_id = _resolve_learner_id(http_request)
        prev_attempts = get_attempts_by_learner(effective_id)
        context_used = request.context_used or determine_context(
            prev_attempts, topic=request.topic
        )[0]
        reward = compute_zpd_reward(request.difficulty, request.percent)

        saved = save_attempt(
            {
                "learner_id": effective_id,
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

        bandit_state = get_bandit_state(effective_id)
        updated_contexts = update_bandit_contexts(
            bandit_state=bandit_state,
            context=context_used,
            difficulty=request.difficulty,
            reward=reward,
        )
        save_bandit_state(effective_id, updated_contexts)
        return saved
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/progress/{learner_id}", response_model=ProgressSummary)
def get_learner_progress(learner_id: str, http_request: Request):
    try:
        effective_id = _resolve_learner_id(http_request)
        attempts = get_attempts_by_learner(effective_id)
        bandit_state = get_bandit_state(effective_id)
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
            learner_id=effective_id,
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