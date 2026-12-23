import type {
  Difficulty,
  SavedCourse,
  SavedDocument,
  SavedQuiz,
} from "./types";

const RAW_API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";
const API_BASE = RAW_API_BASE.replace(/\/+$/, "");

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { detail?: string };
      if (data.detail) {
        message = data.detail;
      }
    } catch {
      const text = await res.text();
      if (text) message = text;
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export async function generateQuiz(
  topic: string,
  numQuestions: number,
  difficulty: Difficulty
): Promise<SavedQuiz> {
  const res = await fetch(`${API_BASE}/generate-quiz`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic,
      num_questions: numQuestions,
      difficulty,
    }),
  });
  return handleResponse<SavedQuiz>(res);
}

export async function generateCourse(
  topic: string,
  numModules: number,
  difficulty: Difficulty
): Promise<SavedCourse> {
  const res = await fetch(`${API_BASE}/generate-course`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic,
      num_modules: numModules,
      difficulty,
    }),
  });
  return handleResponse<SavedCourse>(res);
}

export async function generateQuizFromCourse(
  courseId: string,
  numQuestions = 5
): Promise<SavedQuiz> {
  const res = await fetch(`${API_BASE}/courses/${courseId}/generate-quiz`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ num_questions: numQuestions }),
  });
  return handleResponse<SavedQuiz>(res);
}

export async function fetchQuizzes(): Promise<SavedQuiz[]> {
  const res = await fetch(`${API_BASE}/quizzes`);
  return handleResponse<SavedQuiz[]>(res);
}

export async function fetchCourses(): Promise<SavedCourse[]> {
  const res = await fetch(`${API_BASE}/courses`);
  return handleResponse<SavedCourse[]>(res);
}

export async function deleteQuiz(quizId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/quizzes/${quizId}`, { method: "DELETE" });
  await handleResponse<{ deleted: boolean }>(res);
}

export async function deleteCourse(courseId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/courses/${courseId}`, { method: "DELETE" });
  await handleResponse<{ deleted: boolean }>(res);
}

// --- PDF Document & Hybrid RAG APIs ---
export async function uploadDocument(file: File): Promise<SavedDocument> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(`${API_BASE}/documents/upload`, {
    method: "POST",
    body: formData,
  });
  return handleResponse<SavedDocument>(res);
}

export async function fetchDocuments(): Promise<SavedDocument[]> {
  const res = await fetch(`${API_BASE}/documents`);
  return handleResponse<SavedDocument[]>(res);
}

export async function deleteDocument(docId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/documents/${docId}`, {
    method: "DELETE",
  });
  await handleResponse<{ deleted: boolean }>(res);
}

export async function generateQuizFromDocument(
  docId: string,
  focusTopic: string,
  numQuestions: number,
  difficulty: Difficulty
): Promise<SavedQuiz> {
  const res = await fetch(`${API_BASE}/documents/${docId}/generate-quiz`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      focus_topic: focusTopic,
      num_questions: numQuestions,
      difficulty,
    }),
  });
  return handleResponse<SavedQuiz>(res);
}

export async function generateCourseFromDocument(
  docId: string,
  focusTopic: string,
  numModules: number,
  difficulty: Difficulty
): Promise<SavedCourse> {
  const res = await fetch(`${API_BASE}/documents/${docId}/generate-course`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      focus_topic: focusTopic,
      num_modules: numModules,
      difficulty,
    }),
  });
  return handleResponse<SavedCourse>(res);
}