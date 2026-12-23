export type Difficulty = "Beginner" | "Intermediate" | "Advanced";

export interface AgentStepLog {
  step: string;
  status: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  summary: string;
}

export interface AgentTrace {
  pipeline: string;
  initial_passed: number;
  initial_total: number;
  regenerated_count: number;
  final_passed: number;
  total_latency_ms: number;
  total_input_tokens: number;
  total_output_tokens: number;
  estimated_cost_usd: number;
  flagged_issues: string[];
  steps: AgentStepLog[];
}

export interface QuizQuestion {
  question: string;
  options: string[];
  correct_answer: string;
  explanation: string;
  source_page?: number | null;
  source_chunk_id?: string | null;
  source_quote?: string | null;
}

export interface SavedQuiz {
  id: string;
  created_at: string;
  topic: string;
  title: string;
  difficulty: string;
  estimated_minutes: number;
  source_doc_id?: string | null;
  source_doc_title?: string | null;
  agent_trace?: AgentTrace | null;
  questions: QuizQuestion[];
}

export interface Lesson {
  title: string;
  summary: string;
  content: string;
}

export interface CourseModule {
  module_number: number;
  title: string;
  lessons: Lesson[];
}

export interface SavedCourse {
  id: string;
  created_at: string;
  topic: string;
  title: string;
  description: string;
  difficulty: string;
  estimated_minutes: number;
  source_doc_id?: string | null;
  source_doc_title?: string | null;
  modules: CourseModule[];
}

export interface SavedDocument {
  id: string;
  filename: string;
  title: string;
  page_count: number;
  chunk_count: number;
  created_at: string;
}

export interface UserProfile {
  name: string;
  email: string;
  password: string;
}

export interface QuizAttempt {
  quizId: string;
  quizTitle: string;
  topic: string;
  score: number;
  total: number;
  percent: number;
  takenAt: string;
}

export interface UserProgress {
  completedLessons: Record<string, string[]>;
  quizAttempts: QuizAttempt[];
  generatedIds: string[];
}