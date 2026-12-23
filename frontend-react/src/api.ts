import type {
  AttemptResponse,
  BanditRecommendation,
  Difficulty,
  ProgressSummary,
  QuizDifficultyInput,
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
      const data = (await res.json()) as {
        detail?: string | Array<{ msg?: string }> | Record<string, unknown>;
      };
      if (typeof data.detail === "string") {
        message = data.detail;
      } else if (Array.isArray(data.detail)) {
        message = data.detail
          .map((item) => item.msg || JSON.stringify(item))
          .join("; ");
      } else if (data.detail) {
        message = JSON.stringify(data.detail);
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
  difficulty: QuizDifficultyInput,
  learnerId = "guest"
): Promise<SavedQuiz> {
  const res = await fetch(`${API_BASE}/generate-quiz`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic,
      num_questions: numQuestions,
      difficulty,
      learner_id: learnerId,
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
  difficulty: QuizDifficultyInput,
  learnerId = "guest"
): Promise<SavedQuiz> {
  const res = await fetch(`${API_BASE}/documents/${docId}/generate-quiz`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      focus_topic: focusTopic,
      num_questions: numQuestions,
      difficulty,
      learner_id: learnerId,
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

// --- Adaptive Learning & Contextual Bandit APIs ---
export async function fetchBanditRecommendation(
  learnerId: string,
  topic: string
): Promise<BanditRecommendation> {
  const params = new URLSearchParams({ learner_id: learnerId, topic });
  const res = await fetch(`${API_BASE}/bandit/recommend?${params.toString()}`);
  return handleResponse<BanditRecommendation>(res);
}

export async function recordAttemptBackend(payload: {
  learner_id: string;
  quiz_id: string;
  quiz_title: string;
  topic: string;
  difficulty: Difficulty;
  score: number;
  total: number;
  percent: number;
  context_used?: string;
}): Promise<AttemptResponse> {
  const res = await fetch(`${API_BASE}/progress/attempts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<AttemptResponse>(res);
}

export async function fetchProgressSummary(
  learnerId: string
): Promise<ProgressSummary> {
  const res = await fetch(
    `${API_BASE}/progress/${encodeURIComponent(learnerId)}`
  );
  return handleResponse<ProgressSummary>(res);
}