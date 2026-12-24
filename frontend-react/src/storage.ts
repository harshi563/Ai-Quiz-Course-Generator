import type { QuizAttempt, UserProfile, UserProgress } from "./types";

const TOKEN_KEY = "learnbridge_auth_token_v1";
const SESSION_KEY = "learnbridge_current_user_v1";
const PROGRESS_PREFIX = "learnbridge_progress_v1_";
const GUEST_ID_KEY = "learnbridge_guest_id_v1";

function emptyProgress(): UserProgress {
  return { completedLessons: {}, quizAttempts: [], generatedIds: [] };
}

export function getOrCreateGuestId(): string {
  try {
    const existing = localStorage.getItem(GUEST_ID_KEY);
    if (existing && existing.length >= 8) {
      return existing;
    }
    const generated =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
    localStorage.setItem(GUEST_ID_KEY, generated);
    return generated;
  } catch {
    return "browser-guest-fallback";
  }
}

export function getAuthToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getCurrentUser(): UserProfile | null {
  try {
    const token = getAuthToken();
    const raw = localStorage.getItem(SESSION_KEY);
    if (!token || !raw) return null;
    return JSON.parse(raw) as UserProfile;
  } catch {
    return null;
  }
}

export function setAuthSession(token: string, user: UserProfile): void {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(SESSION_KEY, JSON.stringify(user));
}

export function logoutUser(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(SESSION_KEY);
}

function progressStorageKey(user: UserProfile | null): string {
  return `${PROGRESS_PREFIX}${user ? user.email : "guest"}`;
}

export function loadProgress(user: UserProfile | null): UserProgress {
  try {
    const raw = localStorage.getItem(progressStorageKey(user));
    return raw ? (JSON.parse(raw) as UserProgress) : emptyProgress();
  } catch {
    return emptyProgress();
  }
}

export function saveProgress(
  user: UserProfile | null,
  progress: UserProgress
): void {
  localStorage.setItem(progressStorageKey(user), JSON.stringify(progress));
}

export function toggleLessonProgress(
  user: UserProfile | null,
  courseId: string,
  lessonKey: string
): UserProgress {
  const current = loadProgress(user);
  const existing = current.completedLessons[courseId] || [];
  const updated = existing.includes(lessonKey)
    ? existing.filter((k) => k !== lessonKey)
    : [...existing, lessonKey];

  const next: UserProgress = {
    ...current,
    completedLessons: { ...current.completedLessons, [courseId]: updated },
  };
  saveProgress(user, next);
  return next;
}

export function recordQuizResult(
  user: UserProfile | null,
  attempt: QuizAttempt
): UserProgress {
  const current = loadProgress(user);
  const next: UserProgress = {
    ...current,
    quizAttempts: [attempt, ...current.quizAttempts],
  };
  saveProgress(user, next);
  return next;
}

export function markItemGenerated(
  user: UserProfile | null,
  itemId: string
): UserProgress {
  const current = loadProgress(user);
  if (current.generatedIds.includes(itemId)) return current;
  const next: UserProgress = {
    ...current,
    generatedIds: [itemId, ...current.generatedIds],
  };
  saveProgress(user, next);
  return next;
}