export type Difficulty = "Beginner" | "Intermediate" | "Advanced";
export type QuizDifficultyInput = Difficulty | "Adaptive";

export interface BanditDecision {
  context: string;
  chosen_difficulty: Difficulty;
  sampled_scores: Record<string, number>;
  reason: string;
}

export interface BanditArmStats {
  arm: Difficulty;
  alpha: number;
  beta: number;
  expected_reward: number;
}

export interface BanditRecommendation {
  learner_id: string;
  topic: string;
  context: string;
  topic_avg_percent?: number | null;
  topic_attempts: number;
  recommended_difficulty: Difficulty;
  sampled_scores: Record<string, number>;
  posteriors: BanditArmStats[];
  reason: string;
}

export interface AttemptResponse {
  id: string;
  learner_id: string;
  quiz_id: string;
  quiz_title: string;
  topic: string;
  difficulty: string;
  score: number;
  total: number;
  percent: number;
  reward: number;
  context_used: string;
  taken_at: string;
}

export interface TopicMastery {
  topic: string;
  attempts_count: number;
  avg_percent: number;
  latest_percent: number;
  last_difficulty: string;
  status: "Weak" | "Developing" | "Mastered";
}

export interface ProgressSummary {
  learner_id: string;
  total_attempts: number;
  avg_percent: number;
  weak_topics: string[];
  topic_mastery: TopicMastery[];
  recent_attempts: AttemptResponse[];
  bandit_context: string;
  bandit_posteriors: BanditArmStats[];
}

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
  bandit_decision?: BanditDecision | null;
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
  id: string;
  name: string;
  email: string;
}

export interface AuthResponse {
  token: string;
  user: UserProfile;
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