import { useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Brain,
  CheckCircle2,
  FileText,
  HelpCircle,
  Loader2,
  LogOut,
  Search,
  Sparkles,
  Target,
  Trash2,
  TrendingUp,
  Trophy,
  Upload,
  UserPlus,
} from "lucide-react";
import {
  deleteCourse,
  deleteDocument,
  deleteQuiz,
  fetchBanditRecommendation,
  fetchCourses,
  fetchDocuments,
  fetchProgressSummary,
  fetchQuizzes,
  generateCourse,
  generateCourseFromDocument,
  generateQuiz,
  generateQuizFromCourse,
  generateQuizFromDocument,
  recordAttemptBackend,
  uploadDocument,
} from "./api";
import { AuthModal } from "./components/AuthModal";
import { CourseView } from "./components/CourseView";
import { PastelCover } from "./components/PastelCovers";
import { QuizView } from "./components/QuizView";
import {
  getCurrentUser,
  loadProgress,
  logoutUser,
  markItemGenerated,
  recordQuizResult,
  toggleLessonProgress,
} from "./storage";
import type {
  BanditRecommendation,
  Difficulty,
  ProgressSummary,
  QuizDifficultyInput,
  SavedCourse,
  SavedDocument,
  SavedQuiz,
  UserProfile,
  UserProgress,
} from "./types";

type PageView =
  | "library"
  | "course-studio"
  | "quiz-studio"
  | "progress"
  | "take-quiz"
  | "view-course";

const DIFFICULTIES: Difficulty[] = ["Beginner", "Intermediate", "Advanced"];
const QUIZ_DIFFICULTIES: QuizDifficultyInput[] = [
  "Beginner",
  "Intermediate",
  "Advanced",
  "Adaptive",
];

function normalizeDifficulty(value: string): Difficulty {
  if (value === "Intermediate" || value === "Advanced") return value;
  return "Beginner";
}

export function App() {
  const [view, setView] = useState<PageView>("library");
  const [user, setUser] = useState<UserProfile | null>(() => getCurrentUser());
  const [showAuthModal, setShowAuthModal] = useState(false);
  const [progress, setProgress] = useState<UserProgress>(() =>
    loadProgress(getCurrentUser())
  );
  const [progressSummary, setProgressSummary] =
    useState<ProgressSummary | null>(null);
  const [banditPreview, setBanditPreview] =
    useState<BanditRecommendation | null>(null);
  const [lastBanditFeedback, setLastBanditFeedback] = useState<{
    reward: number;
    contextUsed: string;
  } | null>(null);

  // Data
  const [courses, setCourses] = useState<SavedCourse[]>([]);
  const [quizzes, setQuizzes] = useState<SavedQuiz[]>([]);
  const [documents, setDocuments] = useState<SavedDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Library filters
  const [typeFilter, setTypeFilter] = useState<"all" | "courses" | "quizzes">(
    "all"
  );
  const [levelFilter, setLevelFilter] = useState<"All" | Difficulty>("All");
  const [searchTerm, setSearchTerm] = useState("");

  // Active viewers
  const [activeCourse, setActiveCourse] = useState<SavedCourse | null>(null);
  const [activeQuiz, setActiveQuiz] = useState<SavedQuiz | null>(null);

  // Studio generation
  const [courseMode, setCourseMode] = useState<"topic" | "pdf">("topic");
  const [quizMode, setQuizMode] = useState<"topic" | "pdf">("topic");
  const [selectedDocId, setSelectedDocId] = useState<string>("");
  const [uploadingPdf, setUploadingPdf] = useState(false);

  const [courseTopic, setCourseTopic] = useState("");
  const [courseFocusTopic, setCourseFocusTopic] = useState("");
  const [numModules, setNumModules] = useState(3);
  const [courseDifficulty, setCourseDifficulty] =
    useState<Difficulty>("Beginner");

  const [quizTopic, setQuizTopic] = useState("");
  const [quizFocusTopic, setQuizFocusTopic] = useState("");
  const [numQuestions, setNumQuestions] = useState(5);
  const [quizDifficulty, setQuizDifficulty] =
    useState<QuizDifficultyInput>("Beginner");

  const [generating, setGenerating] = useState<
    "course" | "quiz" | "course-quiz" | null
  >(null);

  const learnerId = user ? user.email : "guest";

  const refreshBackendProgress = async (targetLearnerId: string) => {
    try {
      const summary = await fetchProgressSummary(targetLearnerId);
      setProgressSummary(summary);
    } catch {
      // Keep local progress if backend summary fails
    }
  };

  const loadData = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [cList, qList] = await Promise.all([fetchCourses(), fetchQuizzes()]);
      setCourses(cList);
      setQuizzes(qList);

      const dList = await fetchDocuments().catch(() => [] as SavedDocument[]);
      setDocuments(dList);
      if (dList.length > 0) {
        setSelectedDocId((prev) => prev || dList[0].id);
      }
      await refreshBackendProgress(learnerId);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Could not load library from backend."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  useEffect(() => {
    void refreshBackendProgress(learnerId);
  }, [learnerId]);

  const handleAuthSuccess = (loggedInUser: UserProfile) => {
    setUser(loggedInUser);
    setProgress(loadProgress(loggedInUser));
    setShowAuthModal(false);
  };

  const handleLogout = () => {
    logoutUser();
    setUser(null);
    setProgress(loadProgress(null));
  };

  const handleSampleBandit = async (topicOverride?: string) => {
    const targetTopic =
      topicOverride !== undefined
        ? topicOverride
        : quizMode === "topic"
        ? quizTopic.trim()
        : quizFocusTopic.trim();
    try {
      const rec = await fetchBanditRecommendation(learnerId, targetTopic);
      setBanditPreview(rec);
    } catch {
      // Ignore preview failure silently
    }
  };

  const handlePracticeWeakTopic = async (weakTopic: string) => {
    setErrorMsg(null);
    setGenerating("quiz");
    setLastBanditFeedback(null);
    try {
      const created = await generateQuiz(weakTopic, 5, "Adaptive", learnerId);
      setQuizzes((prev) => [created, ...prev]);
      setProgress(markItemGenerated(user, created.id));
      setActiveQuiz(created);
      setView("take-quiz");
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Failed to generate adaptive practice quiz."
      );
    } finally {
      setGenerating(null);
    }
  };

  const handleUploadPdf = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErrorMsg(null);
    setUploadingPdf(true);
    try {
      const uploaded = await uploadDocument(file);
      setDocuments((prev) => [uploaded, ...prev]);
      setSelectedDocId(uploaded.id);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to upload and index PDF."
      );
    } finally {
      setUploadingPdf(false);
      e.target.value = "";
    }
  };

  const handleDeleteDocument = async (docId: string, title: string) => {
    if (!window.confirm(`Delete indexed PDF "${title}"?`)) return;
    try {
      await deleteDocument(docId);
      setDocuments((prev) => {
        const remaining = prev.filter((d) => d.id !== docId);
        if (selectedDocId === docId) {
          setSelectedDocId(remaining[0]?.id || "");
        }
        return remaining;
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to delete PDF.");
    }
  };

  const handleGenerateCourse = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (courseMode === "topic") {
      if (!courseTopic.trim()) {
        setErrorMsg("Please enter a course topic.");
        return;
      }
      setGenerating("course");
      try {
        const created = await generateCourse(
          courseTopic.trim(),
          numModules,
          courseDifficulty
        );
        setCourses((prev) => [created, ...prev]);
        setProgress(markItemGenerated(user, created.id));
        setActiveCourse(created);
        setCourseTopic("");
        setView("view-course");
      } catch (err) {
        setErrorMsg(
          err instanceof Error ? err.message : "Failed to generate course."
        );
      } finally {
        setGenerating(null);
      }
    } else {
      if (!selectedDocId) {
        setErrorMsg("Please upload or select a PDF document first.");
        return;
      }
      setGenerating("course");
      try {
        const created = await generateCourseFromDocument(
          selectedDocId,
          courseFocusTopic.trim(),
          numModules,
          courseDifficulty
        );
        setCourses((prev) => [created, ...prev]);
        setProgress(markItemGenerated(user, created.id));
        setActiveCourse(created);
        setCourseFocusTopic("");
        setView("view-course");
      } catch (err) {
        setErrorMsg(
          err instanceof Error
            ? err.message
            : "Failed to generate course from PDF."
        );
      } finally {
        setGenerating(null);
      }
    }
  };

  const handleGenerateQuiz = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setLastBanditFeedback(null);

    if (quizMode === "topic") {
      if (!quizTopic.trim()) {
        setErrorMsg("Please enter a quiz topic.");
        return;
      }
      setGenerating("quiz");
      try {
        const created = await generateQuiz(
          quizTopic.trim(),
          numQuestions,
          quizDifficulty,
          learnerId
        );
        setQuizzes((prev) => [created, ...prev]);
        setProgress(markItemGenerated(user, created.id));
        setActiveQuiz(created);
        setQuizTopic("");
        setView("take-quiz");
      } catch (err) {
        setErrorMsg(
          err instanceof Error ? err.message : "Failed to generate quiz."
        );
      } finally {
        setGenerating(null);
      }
    } else {
      if (!selectedDocId) {
        setErrorMsg("Please upload or select a PDF document first.");
        return;
      }
      setGenerating("quiz");
      try {
        const created = await generateQuizFromDocument(
          selectedDocId,
          quizFocusTopic.trim(),
          numQuestions,
          quizDifficulty,
          learnerId
        );
        setQuizzes((prev) => [created, ...prev]);
        setProgress(markItemGenerated(user, created.id));
        setActiveQuiz(created);
        setQuizFocusTopic("");
        setView("take-quiz");
      } catch (err) {
        setErrorMsg(
          err instanceof Error
            ? err.message
            : "Failed to generate quiz from PDF."
        );
      } finally {
        setGenerating(null);
      }
    }
  };

  const handleGenerateCourseQuiz = async (courseId: string) => {
    setErrorMsg(null);
    setLastBanditFeedback(null);
    setGenerating("course-quiz");
    try {
      const created = await generateQuizFromCourse(courseId, 5);
      setQuizzes((prev) => [created, ...prev]);
      setProgress(markItemGenerated(user, created.id));
      setActiveQuiz(created);
      setView("take-quiz");
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Failed to generate quiz from course."
      );
    } finally {
      setGenerating(null);
    }
  };

  const handleDeleteCourse = async (courseId: string, title: string) => {
    if (!window.confirm(`Are you sure you want to delete "${title}"?`)) return;
    try {
      await deleteCourse(courseId);
      setCourses((prev) => prev.filter((c) => c.id !== courseId));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  const handleDeleteQuiz = async (quizId: string, title: string) => {
    if (!window.confirm(`Are you sure you want to delete "${title}"?`)) return;
    try {
      await deleteQuiz(quizId);
      setQuizzes((prev) => prev.filter((q) => q.id !== quizId));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  const filteredCourses = courses.filter((c) => {
    const matchesLevel = levelFilter === "All" || c.difficulty === levelFilter;
    const matchesSearch =
      c.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      c.topic.toLowerCase().includes(searchTerm.toLowerCase());
    return matchesLevel && matchesSearch;
  });

  const filteredQuizzes = quizzes.filter((q) => {
    const matchesLevel = levelFilter === "All" || q.difficulty === levelFilter;
    const matchesSearch =
      q.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      q.topic.toLowerCase().includes(searchTerm.toLowerCase());
    return matchesLevel && matchesSearch;
  });

  // Progress Stats (prefer MongoDB summary when available, fallback to localStorage)
  const totalLessonsCompleted = Object.values(progress.completedLessons).reduce(
    (sum, list) => sum + list.length,
    0
  );
  const attemptsForDisplay =
    progressSummary && progressSummary.recent_attempts.length > 0
      ? progressSummary.recent_attempts.map((a) => ({
          quizId: a.quiz_id,
          quizTitle: a.quiz_title,
          topic: a.topic,
          score: a.score,
          total: a.total,
          percent: a.percent,
          takenAt: a.taken_at,
          difficulty: a.difficulty,
          reward: a.reward,
        }))
      : progress.quizAttempts.map((a) => ({
          ...a,
          difficulty: undefined as string | undefined,
          reward: undefined as number | undefined,
        }));

  const quizzesTakenCount =
    progressSummary && progressSummary.total_attempts > 0
      ? progressSummary.total_attempts
      : progress.quizAttempts.length;

  const avgQuizScore =
    progressSummary && progressSummary.total_attempts > 0
      ? Math.round(progressSummary.avg_percent)
      : progress.quizAttempts.length > 0
      ? Math.round(
          progress.quizAttempts.reduce((s, a) => s + a.percent, 0) /
            progress.quizAttempts.length
        )
      : 0;

  const chartAttempts = [...attemptsForDisplay].slice(0, 10).reverse();
  const chartPoints = chartAttempts.map((a, idx) => {
    const x =
      chartAttempts.length === 1
        ? 300
        : 45 + (idx / (chartAttempts.length - 1)) * 510;
    const y = 140 - (a.percent / 100) * 110;
    return { x, y, percent: a.percent, label: `#${idx + 1}` };
  });

  const navItems = [
    ["library", "Library"],
    ["course-studio", "Course Studio"],
    ["quiz-studio", "Quiz Studio"],
    ["progress", "My Progress"],
  ] as const;

  const renderPdfSelector = () => (
    <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-xs font-semibold text-slate-800">
            Knowledge Base PDFs (Hybrid BM25 + Gemini Embeddings)
          </p>
          <p className="text-[11px] text-slate-500">
            Upload a lecture PDF, paper, or study notes (up to 10 MB / 60 pages).
          </p>
        </div>

        <label className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 cursor-pointer">
          {uploadingPdf ? (
            <>
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Indexing PDF...
            </>
          ) : (
            <>
              <Upload className="h-3.5 w-3.5" />
              Upload PDF
            </>
          )}
          <input
            type="file"
            accept="application/pdf"
            disabled={uploadingPdf}
            onChange={(e) => void handleUploadPdf(e)}
            className="hidden"
          />
        </label>
      </div>

      {documents.length === 0 ? (
        <p className="rounded-lg border border-dashed border-slate-200 bg-white p-3 text-center text-xs text-slate-500">
          No PDFs indexed yet. Click "Upload PDF" above to get started.
        </p>
      ) : (
        <div className="max-h-44 space-y-2 overflow-y-auto pr-1">
          {documents.map((doc) => {
            const isSelected = selectedDocId === doc.id;
            return (
              <div
                key={doc.id}
                onClick={() => setSelectedDocId(doc.id)}
                className={`flex items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs transition cursor-pointer ${
                  isSelected
                    ? "border-blue-600 bg-blue-50/70 text-blue-950"
                    : "border-slate-200 bg-white text-slate-700 hover:border-slate-300"
                }`}
              >
                <div className="flex min-w-0 items-center gap-2">
                  <FileText
                    className={`h-4 w-4 shrink-0 ${
                      isSelected ? "text-blue-600" : "text-slate-400"
                    }`}
                  />
                  <div className="min-w-0">
                    <p className="truncate font-semibold">{doc.title}</p>
                    <p className="text-[11px] text-slate-500">
                      {doc.page_count} pages · {doc.chunk_count} indexed chunks
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={(ev) => {
                    ev.stopPropagation();
                    void handleDeleteDocument(doc.id, doc.title);
                  }}
                  title="Delete PDF"
                  className="shrink-0 p-1 text-slate-400 hover:text-rose-600 cursor-pointer"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );

  return (
    <div className="min-h-screen bg-white text-slate-900 flex flex-col">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
          <button
            type="button"
            onClick={() => setView("library")}
            className="text-lg font-bold tracking-tight text-slate-900 cursor-pointer"
          >
            LearnBridge
          </button>

          <nav className="hidden items-center gap-6 text-sm font-medium md:flex">
            {navItems.map(([key, label]) => {
              const active = view === key;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setView(key)}
                  className={`border-b-2 py-1 transition cursor-pointer ${
                    active
                      ? "border-slate-900 font-semibold text-slate-900"
                      : "border-transparent text-slate-500 hover:text-slate-900"
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center gap-2.5">
            {user ? (
              <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-blue-600 text-[11px] text-white">
                  {user.name[0]?.toUpperCase() || "U"}
                </span>
                <span className="hidden sm:inline">{user.name}</span>
                <button
                  type="button"
                  onClick={handleLogout}
                  title="Log out"
                  className="ml-1 text-slate-400 hover:text-slate-700 cursor-pointer"
                >
                  <LogOut className="h-3.5 w-3.5" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setShowAuthModal(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
              >
                <UserPlus className="h-3.5 w-3.5" />
                Sign Up
              </button>
            )}

            <button
              type="button"
              onClick={() => setView("course-studio")}
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer sm:text-sm"
            >
              New Course
            </button>
          </div>
        </div>

        {/* Mobile Navigation */}
        <nav className="flex items-center gap-2 overflow-x-auto border-t border-slate-100 px-4 py-2 md:hidden">
          {navItems.map(([key, label]) => {
            const active = view === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => setView(key)}
                className={`shrink-0 rounded-lg px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
                  active
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-600 hover:text-slate-900"
                }`}
              >
                {label}
              </button>
            );
          })}
        </nav>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        {errorMsg && (
          <div className="mb-6 flex items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
            <button
              type="button"
              onClick={() => setErrorMsg(null)}
              className="text-xs font-semibold hover:underline cursor-pointer"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* VIEW 1: LIBRARY */}
        {view === "library" && (
          <div className="space-y-8">
            <div className="flex flex-col justify-between gap-6 border-b border-slate-200 pb-8 md:flex-row md:items-end">
              <div>
                <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
                  Learning Library & Assessment Studio
                </h1>
                <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-600 sm:text-base">
                  Study structured multi-module courses, upload PDFs for Hybrid
                  RAG study guides with page citations, and take adaptive
                  agent-verified quizzes powered by Google Gemini & MongoDB Atlas.
                </p>
              </div>

              <div className="flex shrink-0 items-center gap-3">
                <button
                  type="button"
                  onClick={() => setView("course-studio")}
                  className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 cursor-pointer"
                >
                  Generate Course
                </button>
                <button
                  type="button"
                  onClick={() => setView("quiz-studio")}
                  className="rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800 hover:bg-slate-50 cursor-pointer"
                >
                  Generate Quiz
                </button>
              </div>
            </div>

            {/* Filter Bar */}
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex flex-wrap items-center gap-3">
                <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1 text-xs font-medium">
                  {(
                    [
                      ["all", `All (${courses.length + quizzes.length})`],
                      ["courses", `Courses (${courses.length})`],
                      ["quizzes", `Quizzes (${quizzes.length})`],
                    ] as const
                  ).map(([val, label]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setTypeFilter(val)}
                      className={`rounded-lg px-3 py-1.5 transition cursor-pointer ${
                        typeFilter === val
                          ? "bg-white font-semibold text-slate-900 shadow-xs"
                          : "text-slate-500 hover:text-slate-900"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1 text-xs font-medium">
                  {(["All", "Beginner", "Intermediate", "Advanced"] as const).map(
                    (lvl) => (
                      <button
                        key={lvl}
                        type="button"
                        onClick={() => setLevelFilter(lvl)}
                        className={`rounded-lg px-3 py-1.5 transition cursor-pointer ${
                          levelFilter === lvl
                            ? "bg-white font-semibold text-slate-900 shadow-xs"
                            : "text-slate-500 hover:text-slate-900"
                        }`}
                      >
                        {lvl}
                      </button>
                    )
                  )}
                </div>
              </div>

              <div className="relative w-full sm:w-64">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  placeholder="Filter by topic or title..."
                  className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm outline-none focus:border-blue-500"
                />
              </div>
            </div>

            {loading ? (
              <div className="flex items-center justify-center py-16 text-sm text-slate-500">
                <Loader2 className="mr-2 h-5 w-5 animate-spin text-blue-600" />
                Loading library from MongoDB Atlas...
              </div>
            ) : (
              <>
                {/* Courses Section */}
                {typeFilter !== "quizzes" && (
                  <section className="space-y-4">
                    <div className="flex items-center justify-between">
                      <h2 className="text-lg font-bold text-slate-900">
                        Courses
                      </h2>
                      <span className="text-xs text-slate-500">
                        {filteredCourses.length} courses
                      </span>
                    </div>

                    {filteredCourses.length === 0 ? (
                      <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50/50 p-8 text-center">
                        <p className="text-sm font-medium text-slate-600">
                          No courses match your search or difficulty filter.
                        </p>
                        {(searchTerm || levelFilter !== "All") && (
                          <button
                            type="button"
                            onClick={() => {
                              setSearchTerm("");
                              setLevelFilter("All");
                            }}
                            className="mt-3 text-xs font-semibold text-blue-600 hover:underline cursor-pointer"
                          >
                            Reset filters
                          </button>
                        )}
                      </div>
                    ) : (
                      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
                        {filteredCourses.map((course, idx) => {
                          const totalLessons = course.modules.reduce(
                            (sum, m) => sum + m.lessons.length,
                            0
                          );
                          const doneCount = (
                            progress.completedLessons[course.id] || []
                          ).length;
                          const pct =
                            totalLessons > 0
                              ? Math.round((doneCount / totalLessons) * 100)
                              : 0;

                          return (
                            <div
                              key={course.id}
                              className="flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs transition hover:shadow-md"
                            >
                              <PastelCover index={idx} />

                              <div className="flex flex-1 flex-col justify-between p-5">
                                <div>
                                  <p className="text-xs font-medium text-slate-500">
                                    {course.difficulty} · {course.modules.length}{" "}
                                    module{course.modules.length > 1 ? "s" : ""} ·{" "}
                                    {course.estimated_minutes} min
                                  </p>
                                  <h3 className="mt-1.5 text-base font-bold text-slate-900">
                                    {course.title}
                                  </h3>
                                  {course.source_doc_title && (
                                    <span className="mt-1.5 inline-flex items-center gap-1 rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                                      <FileText className="h-3 w-3" />
                                      PDF RAG
                                    </span>
                                  )}
                                  <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-slate-600">
                                    {course.description}
                                  </p>
                                </div>

                                <div className="mt-5 space-y-3">
                                  <div>
                                    <div className="mb-1 flex items-center justify-between text-xs text-slate-500">
                                      <span className="inline-flex items-center gap-1">
                                        <CheckCircle2 className="h-3.5 w-3.5 text-slate-400" />
                                        {doneCount} / {totalLessons} lessons
                                      </span>
                                      <span>{pct}%</span>
                                    </div>
                                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                                      <div
                                        className="h-full rounded-full bg-blue-600 transition-all"
                                        style={{ width: `${pct}%` }}
                                      />
                                    </div>
                                  </div>

                                  <div className="flex items-center justify-between border-t border-slate-100 pt-3">
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setActiveCourse(course);
                                        setView("view-course");
                                      }}
                                      className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-700 cursor-pointer"
                                    >
                                      Open Course
                                      <ArrowRight className="h-3.5 w-3.5" />
                                    </button>

                                    <button
                                      type="button"
                                      onClick={() =>
                                        void handleDeleteCourse(
                                          course.id,
                                          course.title
                                        )
                                      }
                                      title="Delete course"
                                      className="text-slate-400 hover:text-rose-600 cursor-pointer"
                                    >
                                      <Trash2 className="h-4 w-4" />
                                    </button>
                                  </div>
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </section>
                )}

                {/* Quizzes Section */}
                {typeFilter !== "courses" && (
                  <section className="space-y-4 pt-2">
                    <div className="flex items-center justify-between">
                      <h2 className="text-lg font-bold text-slate-900">
                        Assessments & Quizzes
                      </h2>
                      <span className="text-xs text-slate-500">
                        {filteredQuizzes.length} quizzes
                      </span>
                    </div>

                    {filteredQuizzes.length === 0 ? (
                      <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50/50 p-8 text-center">
                        <p className="text-sm font-medium text-slate-600">
                          No quizzes match your search or difficulty filter.
                        </p>
                        {(searchTerm || levelFilter !== "All") && (
                          <button
                            type="button"
                            onClick={() => {
                              setSearchTerm("");
                              setLevelFilter("All");
                            }}
                            className="mt-3 text-xs font-semibold text-blue-600 hover:underline cursor-pointer"
                          >
                            Reset filters
                          </button>
                        )}
                      </div>
                    ) : (
                      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
                        {filteredQuizzes.map((quiz) => {
                          const latestAttempt = attemptsForDisplay.find(
                            (a) => a.quizId === quiz.id
                          );

                          return (
                            <div
                              key={quiz.id}
                              className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-xs transition hover:shadow-md"
                            >
                              <div>
                                <p className="text-xs font-medium text-slate-500">
                                  {quiz.difficulty} · {quiz.questions.length}{" "}
                                  questions · {quiz.topic}
                                </p>
                                <h3 className="mt-1.5 text-base font-bold text-slate-900">
                                  {quiz.title}
                                </h3>
                                <div className="mt-1.5 flex flex-wrap gap-1.5">
                                  {quiz.source_doc_title && (
                                    <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                                      <FileText className="h-3 w-3" />
                                      PDF RAG
                                    </span>
                                  )}
                                  {quiz.bandit_decision && (
                                    <span className="inline-flex items-center gap-1 rounded-full bg-violet-50 px-2 py-0.5 text-[11px] font-semibold text-violet-700">
                                      <Brain className="h-3 w-3" />
                                      Adaptive Bandit
                                    </span>
                                  )}
                                </div>
                                <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                                  Evaluate your understanding of {quiz.topic} with
                                  instant answer grading and explanations.
                                </p>

                                {latestAttempt && (
                                  <span className="mt-3 inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                                    Last score: {latestAttempt.score}/
                                    {latestAttempt.total} ({latestAttempt.percent}%)
                                  </span>
                                )}
                              </div>

                              <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-3">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setLastBanditFeedback(null);
                                    setActiveQuiz(quiz);
                                    setView("take-quiz");
                                  }}
                                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800 cursor-pointer"
                                >
                                  <HelpCircle className="h-3.5 w-3.5" />
                                  Start Quiz
                                </button>

                                <button
                                  type="button"
                                  onClick={() =>
                                    void handleDeleteQuiz(quiz.id, quiz.title)
                                  }
                                  title="Delete quiz"
                                  className="text-slate-400 hover:text-rose-600 cursor-pointer"
                                >
                                  <Trash2 className="h-4 w-4" />
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </section>
                )}
              </>
            )}
          </div>
        )}

        {/* VIEW 2: COURSE STUDIO */}
        {view === "course-studio" && (
          <div className="mx-auto max-w-2xl rounded-2xl border border-slate-200 bg-white p-8 shadow-xs">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
              <Sparkles className="h-3.5 w-3.5" /> AI Course Studio
            </span>
            <h1 className="mt-3 text-2xl font-bold text-slate-900">
              Generate a New Course
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Generate a course from any topic, or upload a PDF to build a
              course grounded in your own notes via Hybrid RAG.
            </p>

            <div className="mt-5 grid grid-cols-2 rounded-xl border border-slate-200 bg-slate-50 p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setCourseMode("topic")}
                className={`rounded-lg py-2 transition cursor-pointer ${
                  courseMode === "topic"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-500 hover:text-slate-900"
                }`}
              >
                From Topic
              </button>
              <button
                type="button"
                onClick={() => setCourseMode("pdf")}
                className={`rounded-lg py-2 transition cursor-pointer ${
                  courseMode === "pdf"
                    ? "bg-white text-blue-700 shadow-xs"
                    : "text-slate-500 hover:text-slate-900"
                }`}
              >
                From PDF (Hybrid RAG)
              </button>
            </div>

            <form
              onSubmit={(e) => void handleGenerateCourse(e)}
              className="mt-6 space-y-5"
            >
              {courseMode === "topic" ? (
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                    Course Topic
                  </label>
                  <input
                    type="text"
                    value={courseTopic}
                    onChange={(e) => setCourseTopic(e.target.value)}
                    placeholder="e.g., Python Decorators, Neural Networks, SQL Indexing"
                    className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm outline-none focus:border-blue-500"
                  />
                </div>
              ) : (
                <>
                  {renderPdfSelector()}
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                      Focus Topic (Optional)
                    </label>
                    <input
                      type="text"
                      value={courseFocusTopic}
                      onChange={(e) => setCourseFocusTopic(e.target.value)}
                      placeholder="Leave blank for entire PDF, or type e.g. Attention Mechanism"
                      className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm outline-none focus:border-blue-500"
                    />
                  </div>
                </>
              )}

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                  Difficulty Level
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {DIFFICULTIES.map((lvl) => (
                    <button
                      key={lvl}
                      type="button"
                      onClick={() => setCourseDifficulty(lvl)}
                      className={`rounded-xl border py-2.5 text-xs font-semibold transition cursor-pointer ${
                        courseDifficulty === lvl
                          ? "border-blue-600 bg-blue-50 text-blue-700"
                          : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                      }`}
                    >
                      {lvl}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="mb-1.5 flex justify-between text-xs font-semibold text-slate-700">
                  <span>Number of Modules</span>
                  <span className="text-blue-600">{numModules}</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={6}
                  value={numModules}
                  onChange={(e) => setNumModules(Number(e.target.value))}
                  className="w-full accent-blue-600"
                />
              </div>

              <button
                type="submit"
                disabled={generating !== null || uploadingPdf}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 py-3 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 cursor-pointer"
              >
                {generating === "course" ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    {courseMode === "pdf"
                      ? "Retrieving Passages & Building Course..."
                      : "Generating Course with Gemini..."}
                  </>
                ) : courseMode === "pdf" ? (
                  "Generate & Save PDF Course"
                ) : (
                  "Generate & Save Course"
                )}
              </button>
            </form>
          </div>
        )}

        {/* VIEW 3: QUIZ STUDIO */}
        {view === "quiz-studio" && (
          <div className="mx-auto max-w-2xl rounded-2xl border border-slate-200 bg-white p-8 shadow-xs">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">
              <Sparkles className="h-3.5 w-3.5" /> AI Quiz Studio
            </span>
            <h1 className="mt-3 text-2xl font-bold text-slate-900">
              Generate a New Assessment Quiz
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Create an agent-verified quiz from a topic or PDF—or let the
              Contextual Thompson Sampling Bandit pick the optimal difficulty.
            </p>

            <div className="mt-5 grid grid-cols-2 rounded-xl border border-slate-200 bg-slate-50 p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setQuizMode("topic")}
                className={`rounded-lg py-2 transition cursor-pointer ${
                  quizMode === "topic"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-500 hover:text-slate-900"
                }`}
              >
                From Topic
              </button>
              <button
                type="button"
                onClick={() => setQuizMode("pdf")}
                className={`rounded-lg py-2 transition cursor-pointer ${
                  quizMode === "pdf"
                    ? "bg-white text-blue-700 shadow-xs"
                    : "text-slate-500 hover:text-slate-900"
                }`}
              >
                From PDF (Hybrid RAG + Citations)
              </button>
            </div>

            <form
              onSubmit={(e) => void handleGenerateQuiz(e)}
              className="mt-6 space-y-5"
            >
              {quizMode === "topic" ? (
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                    Quiz Topic
                  </label>
                  <input
                    type="text"
                    value={quizTopic}
                    onChange={(e) => setQuizTopic(e.target.value)}
                    placeholder="e.g., Python Lists, REST APIs, Database Normalization"
                    className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm outline-none focus:border-blue-500"
                  />
                </div>
              ) : (
                <>
                  {renderPdfSelector()}
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                      Focus Topic (Optional)
                    </label>
                    <input
                      type="text"
                      value={quizFocusTopic}
                      onChange={(e) => setQuizFocusTopic(e.target.value)}
                      placeholder="Leave blank for entire PDF, or type e.g. Loss Functions"
                      className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm outline-none focus:border-blue-500"
                    />
                  </div>
                </>
              )}

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                  Difficulty Level
                </label>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {QUIZ_DIFFICULTIES.map((lvl) => (
                    <button
                      key={lvl}
                      type="button"
                      onClick={() => {
                        setQuizDifficulty(lvl);
                        if (lvl === "Adaptive") {
                          void handleSampleBandit();
                        }
                      }}
                      className={`inline-flex items-center justify-center gap-1 rounded-xl border py-2.5 text-xs font-semibold transition cursor-pointer ${
                        quizDifficulty === lvl
                          ? lvl === "Adaptive"
                            ? "border-violet-600 bg-violet-600 text-white"
                            : "border-slate-900 bg-slate-900 text-white"
                          : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                      }`}
                    >
                      {lvl === "Adaptive" && <Brain className="h-3.5 w-3.5" />}
                      {lvl === "Adaptive" ? "Adaptive" : lvl}
                    </button>
                  ))}
                </div>

                {quizDifficulty === "Adaptive" && (
                  <div className="mt-3 rounded-xl border border-violet-200 bg-violet-50/60 p-3.5 text-xs text-violet-950">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-violet-800">
                        <Brain className="h-4 w-4" />
                        Contextual Thompson Sampling Bandit
                      </span>
                      <button
                        type="button"
                        onClick={() => void handleSampleBandit()}
                        className="rounded-lg border border-violet-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-violet-700 hover:bg-violet-50 cursor-pointer"
                      >
                        Re-sample θ
                      </button>
                    </div>
                    {banditPreview ? (
                      <div className="mt-2 space-y-1">
                        <p>{banditPreview.reason}</p>
                        <p className="text-[11px] text-violet-700">
                          Arm Posteriors ({banditPreview.context}):{" "}
                          {banditPreview.posteriors
                            .map(
                              (p) =>
                                `${p.arm} Beta(${p.alpha}, ${p.beta}) [E=${p.expected_reward}]`
                            )
                            .join(" · ")}
                        </p>
                      </div>
                    ) : (
                      <p className="mt-1.5 text-violet-700">
                        Difficulty will be sampled dynamically from your Beta
                        posteriors when generating.
                      </p>
                    )}
                  </div>
                )}
              </div>

              <div>
                <div className="mb-1.5 flex justify-between text-xs font-semibold text-slate-700">
                  <span>Number of Questions</span>
                  <span className="text-blue-600">{numQuestions}</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={12}
                  value={numQuestions}
                  onChange={(e) => setNumQuestions(Number(e.target.value))}
                  className="w-full accent-blue-600"
                />
              </div>

              <button
                type="submit"
                disabled={generating !== null || uploadingPdf}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 py-3 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60 cursor-pointer"
              >
                {generating === "quiz" ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    {quizMode === "pdf"
                      ? "Running Hybrid RAG + Verifier Agent..."
                      : "Running Generate → Verify Agent..."}
                  </>
                ) : quizMode === "pdf" ? (
                  "Generate & Start Cited PDF Quiz"
                ) : (
                  "Generate & Start Quiz"
                )}
              </button>
            </form>
          </div>
        )}

        {/* VIEW 4: MY PROGRESS & ADAPTIVE BANDIT DASHBOARD */}
        {view === "progress" && (
          <div className="space-y-8">
            <div>
              <h1 className="text-2xl font-bold text-slate-900">
                {user
                  ? `${user.name}'s Learning Progress & Adaptive Bandit`
                  : "My Progress & Adaptive Bandit"}
              </h1>
              <p className="mt-1 text-sm text-slate-600">
                Persisted in MongoDB Atlas—tracks weak topics, quiz scores,
                and your Contextual Thompson Sampling difficulty policy.
              </p>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5">
                <p className="text-xs font-medium text-slate-500">
                  Lessons Completed
                </p>
                <p className="mt-1 text-2xl font-bold text-slate-900">
                  {totalLessonsCompleted}
                </p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-blue-50/60 p-5">
                <p className="text-xs font-medium text-blue-700">
                  Quizzes Taken
                </p>
                <p className="mt-1 text-2xl font-bold text-slate-900">
                  {quizzesTakenCount}
                </p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-emerald-50/60 p-5">
                <p className="text-xs font-medium text-emerald-700">
                  Average Quiz Score
                </p>
                <p className="mt-1 text-2xl font-bold text-slate-900">
                  {avgQuizScore}%
                </p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-violet-50/60 p-5">
                <p className="text-xs font-medium text-violet-700">
                  Weak Topics Flagged
                </p>
                <p className="mt-1 text-2xl font-bold text-slate-900">
                  {progressSummary ? progressSummary.weak_topics.length : 0}
                </p>
              </div>
            </div>

            {/* Weak Topics & Topic Mastery + Contextual Bandit State */}
            {progressSummary && (
              <div className="grid gap-6 lg:grid-cols-2">
                {/* Topic Mastery & Weak Topics */}
                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
                      <AlertTriangle className="h-5 w-5 text-amber-500" />
                      Topic Mastery & Weak Topics
                    </h2>
                    <span className="text-xs text-slate-500">
                      {progressSummary.topic_mastery.length} topic(s)
                    </span>
                  </div>

                  {progressSummary.topic_mastery.length === 0 ? (
                    <p className="mt-3 text-sm text-slate-500">
                      Complete a quiz to unlock automatic weak-topic detection.
                    </p>
                  ) : (
                    <div className="mt-4 space-y-3">
                      {progressSummary.topic_mastery.map((tm) => (
                        <div
                          key={tm.topic}
                          className="rounded-xl border border-slate-200 bg-slate-50/50 p-3.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <p className="text-sm font-semibold text-slate-900">
                                {tm.topic}
                              </p>
                              <p className="text-xs text-slate-500">
                                {tm.attempts_count} attempt(s) · Avg{" "}
                                {tm.avg_percent}% · Latest {tm.latest_percent}%
                              </p>
                            </div>

                            <div className="flex items-center gap-2">
                              <span
                                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                                  tm.status === "Weak"
                                    ? "bg-rose-50 text-rose-700"
                                    : tm.status === "Developing"
                                    ? "bg-amber-50 text-amber-700"
                                    : "bg-emerald-50 text-emerald-700"
                                }`}
                              >
                                {tm.status}
                              </span>

                              {tm.status === "Weak" && (
                                <button
                                  type="button"
                                  disabled={generating !== null}
                                  onClick={() =>
                                    void handlePracticeWeakTopic(tm.topic)
                                  }
                                  className="inline-flex items-center gap-1 rounded-lg bg-violet-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-violet-700 disabled:opacity-50 cursor-pointer"
                                >
                                  {generating === "quiz" ? (
                                    <Loader2 className="h-3 w-3 animate-spin" />
                                  ) : (
                                    <Target className="h-3 w-3" />
                                  )}
                                  Practice Adaptive
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Contextual Bandit Beta Posteriors */}
                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
                      <Brain className="h-5 w-5 text-violet-600" />
                      Contextual Bandit Policy
                    </h2>
                    <span className="rounded-full bg-violet-50 px-2.5 py-0.5 text-xs font-semibold text-violet-700">
                      context: {progressSummary.bandit_context}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    Thompson Sampling maintains Beta(α, β) posteriors over ZPD
                    learning reward for each difficulty arm.
                  </p>

                  <div className="mt-4 space-y-3.5">
                    {progressSummary.bandit_posteriors.map((arm) => {
                      const pct = Math.round(arm.expected_reward * 100);
                      return (
                        <div key={arm.arm} className="space-y-1.5">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-semibold text-slate-800">
                              {arm.arm}
                            </span>
                            <span className="text-slate-600">
                              Beta(α={arm.alpha}, β={arm.beta}) · E[r]=
                              {arm.expected_reward.toFixed(3)}
                            </span>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                            <div
                              className="h-full rounded-full bg-violet-600 transition-all"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            {chartPoints.length > 0 && (
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
                    <TrendingUp className="h-5 w-5 text-blue-600" />
                    Quiz Scores Over Time
                  </h2>
                  <span className="text-xs text-slate-500">
                    Last {chartPoints.length} attempt
                    {chartPoints.length > 1 ? "s" : ""}
                  </span>
                </div>

                <svg viewBox="0 0 600 170" className="w-full max-h-52">
                  {[0, 50, 100].map((pct) => {
                    const y = 140 - (pct / 100) * 110;
                    return (
                      <g key={pct}>
                        <line
                          x1="40"
                          y1={y}
                          x2="570"
                          y2={y}
                          stroke="#e2e8f0"
                          strokeDasharray="4 4"
                        />
                        <text x="8" y={y + 4} fontSize="11" fill="#64748b">
                          {pct}%
                        </text>
                      </g>
                    );
                  })}

                  {chartPoints.length > 1 && (
                    <polyline
                      fill="none"
                      stroke="#2563eb"
                      strokeWidth="2.5"
                      strokeLinejoin="round"
                      strokeLinecap="round"
                      points={chartPoints.map((p) => `${p.x},${p.y}`).join(" ")}
                    />
                  )}

                  {chartPoints.map((p, i) => (
                    <g key={i}>
                      <circle
                        cx={p.x}
                        cy={p.y}
                        r="5"
                        fill="#ffffff"
                        stroke="#2563eb"
                        strokeWidth="2.5"
                      />
                      <text
                        x={p.x}
                        y={p.y - 10}
                        textAnchor="middle"
                        fontSize="11"
                        fontWeight="600"
                        fill="#0f172a"
                      >
                        {p.percent}%
                      </text>
                      <text
                        x={p.x}
                        y="162"
                        textAnchor="middle"
                        fontSize="10"
                        fill="#64748b"
                      >
                        {p.label}
                      </text>
                    </g>
                  ))}
                </svg>
              </div>
            )}

            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
              <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
                <Trophy className="h-5 w-5 text-amber-500" />
                Quiz Results History
              </h2>
              {attemptsForDisplay.length === 0 ? (
                <p className="mt-3 text-sm text-slate-500">
                  No quizzes taken yet. Start any quiz from the Library!
                </p>
              ) : (
                <div className="mt-4 divide-y divide-slate-100">
                  {attemptsForDisplay.map((a, idx) => (
                    <div
                      key={idx}
                      className="flex flex-wrap items-center justify-between gap-3 py-3"
                    >
                      <div>
                        <p className="text-sm font-semibold text-slate-900">
                          {a.quizTitle}
                        </p>
                        <p className="text-xs text-slate-500">
                          {a.topic}
                          {a.difficulty ? ` · ${a.difficulty}` : ""}
                          {a.reward !== undefined
                            ? ` · ZPD reward=${a.reward.toFixed(2)}`
                            : ""}{" "}
                          · {new Date(a.takenAt).toLocaleString()}
                        </p>
                      </div>
                      <span
                        className={`rounded-full px-3 py-1 text-xs font-semibold ${
                          a.percent >= 70
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-amber-50 text-amber-700"
                        }`}
                      >
                        {a.score} / {a.total} ({a.percent}%)
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* VIEW 5: COURSE VIEWER */}
        {view === "view-course" && activeCourse && (
          <CourseView
            key={activeCourse.id}
            course={activeCourse}
            completedLessons={progress.completedLessons[activeCourse.id] || []}
            onToggleLesson={(lessonKey) =>
              setProgress(toggleLessonProgress(user, activeCourse.id, lessonKey))
            }
            onGenerateQuiz={() => void handleGenerateCourseQuiz(activeCourse.id)}
            generatingQuiz={generating === "course-quiz"}
            onBack={() => setView("library")}
          />
        )}

        {/* VIEW 6: QUIZ PLAYER */}
        {view === "take-quiz" && activeQuiz && (
          <QuizView
            key={activeQuiz.id}
            quiz={activeQuiz}
            lastBanditFeedback={lastBanditFeedback}
            onBack={() => setView("library")}
            onSubmitAttempt={(score, total, percent) => {
              setProgress(
                recordQuizResult(user, {
                  quizId: activeQuiz.id,
                  quizTitle: activeQuiz.title,
                  topic: activeQuiz.topic,
                  score,
                  total,
                  percent,
                  takenAt: new Date().toISOString(),
                })
              );

              void recordAttemptBackend({
                learner_id: learnerId,
                quiz_id: activeQuiz.id,
                quiz_title: activeQuiz.title,
                topic: activeQuiz.topic,
                difficulty: normalizeDifficulty(activeQuiz.difficulty),
                score,
                total,
                percent,
                context_used: activeQuiz.bandit_decision?.context,
              })
                .then((saved) => {
                  setLastBanditFeedback({
                    reward: saved.reward,
                    contextUsed: saved.context_used,
                  });
                  return refreshBackendProgress(learnerId);
                })
                .catch(() => {
                  // Local progress is already recorded
                });
            }}
          />
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-slate-50/50 py-5 text-xs text-slate-500">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 sm:px-6">
          <span>LearnBridge — AI Quiz and Course Generator</span>
          <div className="flex items-center gap-5">
            <button
              type="button"
              onClick={() => setView("library")}
              className="hover:text-slate-900 cursor-pointer"
            >
              Library
            </button>
            <button
              type="button"
              onClick={() => setView("course-studio")}
              className="hover:text-slate-900 cursor-pointer"
            >
              Course Studio
            </button>
            <button
              type="button"
              onClick={() => setView("quiz-studio")}
              className="hover:text-slate-900 cursor-pointer"
            >
              Quiz Studio
            </button>
            <button
              type="button"
              onClick={() => setView("progress")}
              className="hover:text-slate-900 cursor-pointer"
            >
              My Progress
            </button>
          </div>
        </div>
      </footer>

      {showAuthModal && (
        <AuthModal
          onClose={() => setShowAuthModal(false)}
          onSuccess={handleAuthSuccess}
        />
      )}
    </div>
  );
}

export default App;