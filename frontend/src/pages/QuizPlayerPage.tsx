import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  RotateCcw,
  XCircle,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api, downloadFile } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { Quiz, QuizAttempt } from '../types';

export const QuizPlayerPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const quizId = Number(id);
  const { showToast } = useToast();

  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [timerEnabled, setTimerEnabled] = useState(true);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [attempt, setAttempt] = useState<QuizAttempt | null>(null);

  const loadQuiz = useCallback(async () => {
    try {
      const q = await api.getQuiz(quizId, false);
      setQuiz(q);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load quiz', 'error');
    }
  }, [quizId, showToast]);

  useEffect(() => {
    loadQuiz();
  }, [loadQuiz]);

  useEffect(() => {
    if (!timerEnabled || attempt || !quiz) return;
    const t = setInterval(() => setElapsedSec((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [timerEnabled, attempt, quiz]);

  if (!quiz || !quiz.questions) {
    return <div className="text-sm text-slate-500 py-8">Loading interactive quiz...</div>;
  }

  const questions = quiz.questions;
  const currentQ = questions[currentIdx];

  const handleSubmit = async () => {
    setSubmitting(true);
    try {
      const payload = questions.map((q) => ({
        question_id: q.id,
        user_answer: answers[q.id] || null,
      }));
      const res = await api.submitQuiz(quiz.id, payload, timerEnabled ? elapsedSec : undefined);
      setAttempt(res);
      showToast(`Quiz submitted! Score: ${res.score_percent}%`, 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Submission failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRetake = () => {
    setAnswers({});
    setCurrentIdx(0);
    setElapsedSec(0);
    setAttempt(null);
  };

  const formatTimer = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  };

  if (attempt) {
    return (
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <Link to="/quizzes" className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-indigo-600">
              <ArrowLeft className="h-3.5 w-3.5" /> Back to My Quizzes
            </Link>
            <h1 className="text-2xl font-bold tracking-tight mt-1">{attempt.quiz_title} — Performance Report</h1>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => downloadFile(`/api/quizzes/attempts/${attempt.attempt_id}/export/pdf`, `quiz_report_${attempt.attempt_id}.pdf`)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-900 text-xs font-semibold cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" /> Report PDF
            </button>
            <button
              onClick={() => downloadFile(`/api/quizzes/${quiz.id}/export/pdf?answer_key=true`, `quiz_${quiz.id}_answer_key.pdf`)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-900 text-xs font-semibold cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" /> Answer Key PDF
            </button>
            <button
              onClick={handleRetake}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Retake Quiz
            </button>
          </div>
        </div>

        {/* Score Summary Cards */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-4">
            <div className="text-xs text-slate-500">Score</div>
            <div className="text-2xl font-bold text-indigo-600 mt-1">{attempt.score_percent}%</div>
          </div>
          <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-4">
            <div className="text-xs text-slate-500">Total</div>
            <div className="text-2xl font-bold mt-1">{attempt.total_questions}</div>
          </div>
          <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-4">
            <div className="text-xs text-slate-500">Correct</div>
            <div className="text-2xl font-bold text-emerald-600 mt-1">{attempt.correct_count}</div>
          </div>
          <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-4">
            <div className="text-xs text-slate-500">Incorrect</div>
            <div className="text-2xl font-bold text-rose-600 mt-1">{attempt.incorrect_count}</div>
          </div>
          <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-4">
            <div className="text-xs text-slate-500">Unanswered</div>
            <div className="text-2xl font-bold text-amber-600 mt-1">{attempt.unanswered_count}</div>
          </div>
        </div>

        {/* Charts */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5">
            <h2 className="text-sm font-semibold mb-4">Topic-wise Accuracy (%)</h2>
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={attempt.topic_breakdown}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="topic" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="accuracy_percent" fill="#4F46E5" radius={[6, 6, 0, 0]} name="Accuracy %" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5">
            <h2 className="text-sm font-semibold mb-4">Difficulty-wise Accuracy (%)</h2>
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={attempt.difficulty_breakdown}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="difficulty" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="accuracy_percent" fill="#10B981" radius={[6, 6, 0, 0]} name="Accuracy %" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {attempt.weak_areas.length > 0 && (
          <div className="rounded-xl border border-amber-200 dark:border-amber-900 bg-amber-50/70 dark:bg-amber-950/30 p-4 flex items-start gap-3">
            <AlertCircle className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
            <div className="text-xs">
              <div className="font-semibold text-amber-900 dark:text-amber-200">Areas Requiring Improvement</div>
              <p className="text-amber-800 dark:text-amber-300 mt-0.5">
                Review these topics from the lecture: {attempt.weak_areas.join(', ')}
              </p>
            </div>
          </div>
        )}

        {/* Question-by-Question Review */}
        <div className="space-y-3">
          <h2 className="text-sm font-semibold">Detailed Answer Review</h2>
          {attempt.question_review.map((qr, idx) => (
            <div
              key={qr.question_id}
              className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5 space-y-2.5"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="text-sm font-semibold">
                  Q{idx + 1}. {qr.question_text}
                </div>
                {qr.is_correct ? (
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-600 shrink-0">
                    <CheckCircle2 className="h-4 w-4" /> Correct
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-rose-600 shrink-0">
                    <XCircle className="h-4 w-4" /> Incorrect
                  </span>
                )}
              </div>
              <div className="text-xs flex flex-wrap gap-2 text-slate-500">
                <span>Topic: {qr.topic}</span>
                <span>• Difficulty: {qr.difficulty}</span>
                {qr.timestamp_ref && <span>• Timestamp: {qr.timestamp_ref}</span>}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs pt-1">
                <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-zinc-800">
                  <span className="text-slate-400 block">Your Answer</span>
                  <span className={qr.is_correct ? 'text-emerald-600 font-medium' : 'text-rose-600 font-medium'}>
                    {qr.user_answer || 'Unanswered'}
                  </span>
                </div>
                <div className="p-2.5 rounded-lg bg-emerald-50/70 dark:bg-emerald-950/30">
                  <span className="text-slate-400 block">Correct Answer</span>
                  <span className="text-emerald-700 dark:text-emerald-300 font-medium">{qr.correct_answer}</span>
                </div>
              </div>
              {qr.explanation && (
                <p className="text-xs text-slate-600 dark:text-zinc-300 pt-1">
                  <strong>Explanation:</strong> {qr.explanation}
                </p>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  }

  // Active Interactive Quiz Mode
  const letters = ['A', 'B', 'C', 'D'];
  const answeredCount = Object.values(answers).filter((v) => v && v.trim()).length;

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/quizzes" className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-indigo-600">
            <ArrowLeft className="h-3.5 w-3.5" /> My Quizzes
          </Link>
          <h1 className="text-xl font-bold tracking-tight mt-0.5">{quiz.title}</h1>
        </div>

        <div className="flex items-center gap-3">
          <label className="inline-flex items-center gap-1.5 text-xs text-slate-600 dark:text-zinc-300 cursor-pointer">
            <input
              type="checkbox"
              checked={timerEnabled}
              onChange={(e) => setTimerEnabled(e.target.checked)}
              className="accent-indigo-600"
            />
            Timer
          </label>
          {timerEnabled && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-100 dark:bg-zinc-800 font-mono text-xs font-semibold">
              <Clock className="h-3.5 w-3.5 text-indigo-500" />
              {formatTimer(elapsedSec)}
            </span>
          )}
        </div>
      </div>

      {/* Question Navigation Pills */}
      <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-4">
        <div className="flex items-center justify-between text-xs text-slate-500 mb-3">
          <span>
            Question {currentIdx + 1} of {questions.length}
          </span>
          <span>{answeredCount} answered</span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {questions.map((q, idx) => {
            const isAnswered = Boolean(answers[q.id]?.trim());
            const isCurrent = idx === currentIdx;
            return (
              <button
                key={q.id}
                onClick={() => setCurrentIdx(idx)}
                className={`h-8 w-8 rounded-lg text-xs font-semibold cursor-pointer transition-colors ${
                  isCurrent
                    ? 'bg-indigo-600 text-white'
                    : isAnswered
                    ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300'
                    : 'bg-slate-100 text-slate-600 dark:bg-zinc-800 dark:text-zinc-400'
                }`}
              >
                {idx + 1}
              </button>
            );
          })}
        </div>
      </div>

      {/* Single Question Card */}
      <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6 space-y-5">
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="px-2.5 py-0.5 rounded-full bg-indigo-50 dark:bg-indigo-950/50 text-indigo-700 dark:text-indigo-300 font-medium">
            {currentQ.topic}
          </span>
          <div className="flex items-center gap-2 text-slate-400">
            <span className="uppercase font-semibold">{currentQ.difficulty}</span>
            {currentQ.timestamp_ref && <span className="font-mono">• {currentQ.timestamp_ref}</span>}
          </div>
        </div>

        <h2 className="text-base font-semibold leading-relaxed">{currentQ.question_text}</h2>

        {currentQ.options && currentQ.options.length > 0 ? (
          <div className="space-y-2.5">
            {currentQ.options.map((opt, oi) => {
              const selected = answers[currentQ.id] === opt;
              return (
                <button
                  key={oi}
                  type="button"
                  onClick={() => setAnswers((prev) => ({ ...prev, [currentQ.id]: opt }))}
                  className={`w-full text-left p-3.5 rounded-xl border text-sm transition-all flex items-center gap-3 cursor-pointer ${
                    selected
                      ? 'border-indigo-600 bg-indigo-50/70 dark:bg-indigo-950/40 dark:border-indigo-500 font-medium'
                      : 'border-slate-200 dark:border-zinc-800 hover:border-slate-300 dark:hover:border-zinc-700'
                  }`}
                >
                  <span
                    className={`h-7 w-7 rounded-lg flex items-center justify-center text-xs font-semibold shrink-0 ${
                      selected
                        ? 'bg-indigo-600 text-white'
                        : 'bg-slate-100 dark:bg-zinc-800 text-slate-600 dark:text-zinc-300'
                    }`}
                  >
                    {currentQ.question_type === 'true_false' ? opt.charAt(0) : letters[oi] || oi + 1}
                  </span>
                  <span>{opt}</span>
                </button>
              );
            })}
          </div>
        ) : (
          <textarea
            rows={4}
            value={answers[currentQ.id] || ''}
            onChange={(e) => setAnswers((prev) => ({ ...prev, [currentQ.id]: e.target.value }))}
            placeholder="Type your answer here..."
            className="w-full p-3.5 text-sm rounded-xl border border-slate-200 dark:border-zinc-700 bg-slate-50 dark:bg-zinc-800"
          />
        )}

        <div className="pt-4 border-t border-slate-100 dark:border-zinc-800 flex items-center justify-between">
          <button
            type="button"
            disabled={currentIdx === 0}
            onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
            className="inline-flex items-center gap-1 px-4 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 text-xs font-semibold disabled:opacity-40 cursor-pointer"
          >
            <ChevronLeft className="h-4 w-4" /> Previous
          </button>

          <div className="flex items-center gap-2">
            {currentIdx < questions.length - 1 ? (
              <button
                type="button"
                onClick={() => setCurrentIdx((i) => Math.min(questions.length - 1, i + 1))}
                className="inline-flex items-center gap-1 px-4 py-2 rounded-lg bg-slate-900 dark:bg-zinc-100 text-white dark:text-zinc-900 text-xs font-semibold cursor-pointer"
              >
                Next <ChevronRight className="h-4 w-4" />
              </button>
            ) : (
              <button
                type="button"
                onClick={handleSubmit}
                disabled={submitting}
                className="px-5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {submitting ? 'Grading...' : 'Submit Quiz'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
