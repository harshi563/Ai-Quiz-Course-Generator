import os
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.agent import run_quiz_agent
from backend.db import (
    DatabaseError,
    delete_course,
    delete_document,
    delete_quiz,
    get_all_courses,
    get_all_documents,
    get_all_quizzes,
    get_chunks_by_doc_id,
    get_course_by_id,
    get_document_by_id,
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
    CourseQuizRequest,
    CourseRequest,
    DocumentCourseRequest,
    DocumentQuizRequest,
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

load_dotenv()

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
def create_quiz(request: QuizRequest):
    try:
        quiz = run_quiz_agent(
            mode="topic",
            topic=request.topic,
            num_questions=request.num_questions,
            difficulty=request.difficulty,
        )
        return save_quiz(quiz.model_dump())
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/generate-course", response_model=SavedCourse)
def create_course(request: CourseRequest):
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
def create_quiz_from_course(course_id: str, request: CourseQuizRequest):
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
def upload_document(file: UploadFile = File(...)):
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
def create_quiz_from_document(doc_id: str, request: DocumentQuizRequest):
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
            top_k=min(10, len(chunks)),
        )
        quiz = run_quiz_agent(
            mode="rag",
            doc_id=doc_id,
            doc_title=doc["title"],
            chunks=relevant_chunks,
            num_questions=request.num_questions,
            difficulty=request.difficulty,
            focus_topic=request.focus_topic,
        )
        return save_quiz(quiz.model_dump())
    except RAGError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/documents/{doc_id}/generate-course", response_model=SavedCourse)
def create_course_from_document(doc_id: str, request: DocumentCourseRequest):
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