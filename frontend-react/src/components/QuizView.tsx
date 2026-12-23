import { useState } from "react";
import {
  ArrowLeft,
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  HelpCircle,
  Quote,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import type { SavedQuiz } from "../types";

interface QuizViewProps {
  quiz: SavedQuiz;
  onBack: () => void;
  onSubmitAttempt: (score: number, total: number, percent: number) => void;
  lastBanditFeedback?: { reward: number; contextUsed: string } | null;
}

export function QuizView({
  quiz,
  onBack,
  onSubmitAttempt,
  lastBanditFeedback,
}: QuizViewProps) {
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [submitted, setSubmitted] = useState(false);
  const [showTrace, setShowTrace] = useState(false);

  const total = quiz.questions.length;
  const answeredCount = Object.keys(answers).length;
  const allAnswered = total > 0 && answeredCount === total;
  const score = quiz.questions.reduce(
    (acc, q, idx) => acc + (answers[idx] === q.correct_answer ? 1 : 0),
    0
  );
  const percent = total > 0 ? Math.round((score / total) * 100) : 0;
  const trace = quiz.agent_trace;
  const bandit = quiz.bandit_decision;

  const handleSubmit = () => {
    if (!allAnswered) return;
    setSubmitted(true);
    onSubmitAttempt(score, total, percent);
  };

  const handleReset = () => {
    setAnswers({});
    setSubmitted(false);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 cursor-pointer"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Library
      </button>

      {/* Quiz Header */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs font-medium text-slate-500">
              {quiz.difficulty} · {total} questions · {quiz.topic}
            </p>
            <h2 className="mt-1 text-2xl font-bold text-slate-900">
              {quiz.title}
            </h2>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {quiz.source_doc_title && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700">
                  <FileText className="h-3.5 w-3.5" />
                  Grounded in PDF: {quiz.source_doc_title}
                </span>
              )}
              {trace && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Agent Verified · {trace.final_passed}/{trace.initial_total}{" "}
                  passed · {(trace.total_latency_ms / 1000).toFixed(1)}s
                </span>
              )}
              {bandit && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-violet-50 px-2.5 py-0.5 text-xs font-semibold text-violet-700">
                  <Brain className="h-3.5 w-3.5" />
                  Bandit Selected: {bandit.chosen_difficulty} ({bandit.context})
                </span>
              )}
            </div>
          </div>

          <div className="rounded-xl bg-slate-50 px-4 py-2 text-right border border-slate-200">
            <p className="text-xs text-slate-500">
              {submitted ? "Result" : "Progress"}
            </p>
            <p className="text-lg font-bold text-slate-900">
              {submitted
                ? `${score} / ${total} (${percent}%)`
                : `${answeredCount} / ${total}`}
            </p>
          </div>
        </div>

        {bandit && (
          <div className="mt-4 rounded-xl border border-violet-100 bg-violet-50/50 px-3.5 py-2.5 text-xs text-violet-900">
            <p className="font-medium">{bandit.reason}</p>
            <p className="mt-1 text-[11px] text-violet-700">
              Sampled θ — Beginner:{" "}
              {bandit.sampled_scores.Beginner?.toFixed(3) ?? "—"} ·
              Intermediate:{" "}
              {bandit.sampled_scores.Intermediate?.toFixed(3) ?? "—"} ·
              Advanced: {bandit.sampled_scores.Advanced?.toFixed(3) ?? "—"}
            </p>
          </div>
        )}

        <div className="mt-4 h-2 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              submitted
                ? percent >= 70
                  ? "bg-emerald-500"
                  : "bg-amber-500"
                : "bg-blue-600"
            }`}
            style={{
              width: `${
                submitted
                  ? percent
                  : total > 0
                  ? Math.round((answeredCount / total) * 100)
                  : 0
              }%`,
            }}
          />
        </div>
      </div>

      {/* Multi-Step Agent Verification Trace */}
      {trace && (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
          <button
            type="button"
            onClick={() => setShowTrace((prev) => !prev)}
            className="flex w-full items-center justify-between gap-3 px-5 py-3.5 text-left hover:bg-slate-50/70 cursor-pointer"
          >
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1.5 font-semibold text-slate-800">
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
                Agent Verification Trace
              </span>
              <span className="text-slate-400">·</span>
              <span className="text-slate-600">
                {trace.regenerated_count > 0
                  ? `${trace.regenerated_count} question(s) auto-repaired`
                  : "All questions passed on first audit"}
              </span>
              <span className="text-slate-400">·</span>
              <span className="text-slate-500">
                {trace.total_input_tokens + trace.total_output_tokens} tokens · $
                {trace.estimated_cost_usd.toFixed(5)}
              </span>
            </div>

            {showTrace ? (
              <ChevronUp className="h-4 w-4 shrink-0 text-slate-400" />
            ) : (
              <ChevronDown className="h-4 w-4 shrink-0 text-slate-400" />
            )}
          </button>

          {showTrace && (
            <div className="space-y-4 border-t border-slate-200 bg-slate-50/50 p-5 text-xs">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-xl border border-slate-200 bg-white p-3">
                  <p className="text-slate-500">Initial Audit</p>
                  <p className="mt-0.5 text-sm font-bold text-slate-900">
                    {trace.initial_passed} / {trace.initial_total}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-3">
                  <p className="text-slate-500">Regenerated</p>
                  <p className="mt-0.5 text-sm font-bold text-slate-900">
                    {trace.regenerated_count}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-3">
                  <p className="text-slate-500">Final Pass</p>
                  <p className="mt-0.5 text-sm font-bold text-emerald-700">
                    {trace.final_passed} / {trace.initial_total}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-200 bg-white p-3">
                  <p className="text-slate-500">Latency & Cost</p>
                  <p className="mt-0.5 text-sm font-bold text-slate-900">
                    {(trace.total_latency_ms / 1000).toFixed(2)}s · $
                    {trace.estimated_cost_usd.toFixed(5)}
                  </p>
                </div>
              </div>

              {trace.flagged_issues.length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 text-amber-900">
                  <p className="font-semibold">
                    Issues Caught & Auto-Repaired by Critic:
                  </p>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4">
                    {trace.flagged_issues.map((issue, i) => (
                      <li key={i}>{issue}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="space-y-2">
                <p className="font-semibold text-slate-700">Pipeline Steps</p>
                {trace.steps.map((s, i) => (
                  <div
                    key={i}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5"
                  >
                    <div className="flex items-center gap-2">
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-800">
                        {s.step}
                      </span>
                      <span className="text-slate-700">{s.summary}</span>
                    </div>
                    <span className="text-[11px] text-slate-500">
                      {s.latency_ms}ms · {s.input_tokens + s.output_tokens}{" "}
                      tokens · ${s.estimated_cost_usd.toFixed(5)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Questions */}
      <div className="space-y-4">
        {quiz.questions.map((q, qIdx) => {
          const chosen = answers[qIdx];
          const isCorrect = chosen === q.correct_answer;
          const hasCitation = Boolean(
            q.source_page || q.source_chunk_id || q.source_quote
          );

          return (
            <div
              key={qIdx}
              className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs"
            >
              <div className="mb-4 flex items-start justify-between gap-3">
                <div>
                  <span className="text-xs font-semibold uppercase tracking-wide text-blue-600">
                    Question {qIdx + 1} of {total}
                  </span>
                  <h3 className="mt-1 text-base font-semibold text-slate-900">
                    {q.question}
                  </h3>
                </div>

                {submitted && (
                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${
                      isCorrect
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-rose-50 text-rose-700"
                    }`}
                  >
                    {isCorrect ? (
                      <>
                        <CheckCircle2 className="h-3.5 w-3.5" /> Correct
                      </>
                    ) : (
                      <>
                        <XCircle className="h-3.5 w-3.5" /> Incorrect
                      </>
                    )}
                  </span>
                )}
              </div>

              <div className="grid gap-2.5">
                {q.options.map((opt, optIdx) => {
                  const isSelected = chosen === opt;
                  const isAnswer = opt === q.correct_answer;

                  let style =
                    "border-slate-200 bg-slate-50/50 text-slate-700 hover:border-blue-300 hover:bg-blue-50/40";
                  if (!submitted && isSelected) {
                    style =
                      "border-blue-600 bg-blue-50 text-blue-900 ring-1 ring-blue-600";
                  } else if (submitted && isAnswer) {
                    style =
                      "border-emerald-500 bg-emerald-50 text-emerald-900";
                  } else if (submitted && isSelected && !isAnswer) {
                    style = "border-rose-400 bg-rose-50 text-rose-900";
                  }

                  return (
                    <button
                      key={optIdx}
                      type="button"
                      disabled={submitted}
                      onClick={() =>
                        setAnswers((prev) => ({ ...prev, [qIdx]: opt }))
                      }
                      className={`flex w-full items-center justify-between rounded-xl border px-4 py-3 text-left text-sm font-medium transition ${style}`}
                    >
                      <span>{opt}</span>
                      {submitted && isAnswer && (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                      )}
                      {submitted && isSelected && !isAnswer && (
                        <XCircle className="h-4 w-4 shrink-0 text-rose-600" />
                      )}
                    </button>
                  );
                })}
              </div>

              {submitted && q.explanation && (
                <div className="mt-4 space-y-2.5">
                  <div className="flex items-start gap-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-sm text-slate-700">
                    <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
                    <p>
                      <span className="font-semibold text-slate-900">
                        Explanation:{" "}
                      </span>
                      {q.explanation}
                    </p>
                  </div>

                  {hasCitation && (
                    <div className="rounded-xl border border-blue-100 bg-blue-50/50 p-3.5 text-xs text-slate-700">
                      <div className="mb-1.5 flex flex-wrap items-center gap-2 font-semibold text-blue-800">
                        <span className="inline-flex items-center gap-1">
                          <Quote className="h-3.5 w-3.5" />
                          Source Citation
                        </span>
                        {q.source_page && (
                          <span className="rounded-md bg-white px-2 py-0.5 text-[11px] text-blue-700 border border-blue-200">
                            Page {q.source_page}
                          </span>
                        )}
                        {q.source_chunk_id && (
                          <span className="rounded-md bg-white px-2 py-0.5 text-[11px] text-slate-600 border border-slate-200">
                            Chunk {q.source_chunk_id}
                          </span>
                        )}
                      </div>
                      {q.source_quote && (
                        <p className="italic leading-relaxed text-slate-600">
                          "{q.source_quote}"
                        </p>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Footer */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        {!submitted ? (
          <>
            <p className="text-sm text-slate-500">
              {allAnswered
                ? "All questions answered! Your result will update My Progress & the Bandit policy."
                : `Answer all ${total} questions to submit (${
                    total - answeredCount
                  } remaining).`}
            </p>
            <button
              type="button"
              onClick={handleSubmit}
              disabled={!allAnswered}
              className="rounded-lg bg-slate-900 px-6 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-45 cursor-pointer"
            >
              Submit Answers
            </button>
          </>
        ) : (
          <>
            <div>
              <p className="text-lg font-bold text-slate-900">
                Score saved: {score} / {total} ({percent}%)
              </p>
              <p className="text-sm text-slate-500">
                {percent >= 75
                  ? "Great mastery! Recorded in MongoDB & your progress log."
                  : "Review the explanations above and try again anytime."}
              </p>
              {lastBanditFeedback && (
                <p className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-violet-50 px-2.5 py-0.5 text-xs font-semibold text-violet-700">
                  <Brain className="h-3.5 w-3.5" />
                  Bandit Posterior Updated · context={lastBanditFeedback.contextUsed} · ZPD Reward={lastBanditFeedback.reward.toFixed(2)}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-800 hover:bg-slate-50 cursor-pointer"
            >
              <RotateCcw className="h-4 w-4" />
              Retake Quiz
            </button>
          </>
        )}
      </div>
    </div>
  );
}