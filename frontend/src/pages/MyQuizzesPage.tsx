import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Download, ListChecks, Play, PlusCircle, Trash2 } from 'lucide-react';
import { api, downloadFile } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { Quiz } from '../types';

export const MyQuizzesPage: React.FC = () => {
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setQuizzes(await api.listQuizzes());
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load quizzes', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleDelete = async (id: number) => {
    try {
      await api.deleteQuiz(id);
      setQuizzes((prev) => prev.filter((q) => q.id !== id));
      showToast('Quiz deleted.', 'info');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">My Quizzes</h1>
          <p className="text-sm text-slate-500 dark:text-zinc-400 mt-0.5">
            Take interactive quizzes, review previous scores, and export PDF question papers or answer keys.
          </p>
        </div>
        <Link
          to="/quiz-generator"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
        >
          <PlusCircle className="h-4 w-4" /> New Quiz
        </Link>
      </div>

      {loading ? (
        <div className="text-sm text-slate-500 py-8">Loading quizzes...</div>
      ) : quizzes.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-12 text-center">
          <ListChecks className="h-10 w-10 text-slate-300 dark:text-zinc-700 mx-auto mb-3" />
          <div className="text-sm font-semibold">No quizzes generated yet</div>
          <p className="text-xs text-slate-500 mt-1 mb-4">Generate your first quiz from any transcribed lecture.</p>
          <Link
            to="/quiz-generator"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold"
          >
            Generate Quiz
          </Link>
        </div>
      ) : (
        <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-zinc-800/60 text-slate-500 dark:text-zinc-400">
                <tr>
                  <th className="px-5 py-3 font-medium">Quiz Title</th>
                  <th className="px-5 py-3 font-medium">Questions</th>
                  <th className="px-5 py-3 font-medium">Difficulty</th>
                  <th className="px-5 py-3 font-medium">Latest Score</th>
                  <th className="px-5 py-3 font-medium">Attempts</th>
                  <th className="px-5 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-zinc-800">
                {quizzes.map((q) => (
                  <tr key={q.id}>
                    <td className="px-5 py-3.5">
                      <div className="font-semibold text-sm">{q.title}</div>
                      <div className="text-[11px] text-slate-400">{q.provider_used} • {q.model_used}</div>
                    </td>
                    <td className="px-5 py-3.5">{q.num_questions} ({q.question_type})</td>
                    <td className="px-5 py-3.5 capitalize">{q.difficulty}</td>
                    <td className="px-5 py-3.5 font-semibold">
                      {q.latest_score !== null ? `${q.latest_score}%` : '—'}
                    </td>
                    <td className="px-5 py-3.5">{q.attempts_count}</td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          onClick={() => navigate(`/quizzes/${q.id}`)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-semibold cursor-pointer"
                        >
                          <Play className="h-3 w-3" /> Take
                        </button>
                        <button
                          onClick={() => downloadFile(`/api/quizzes/${q.id}/export/pdf?answer_key=false`, `quiz_${q.id}.pdf`)}
                          className="p-1.5 rounded-lg border border-slate-200 dark:border-zinc-700 hover:bg-slate-50 dark:hover:bg-zinc-800 cursor-pointer"
                          title="Download Quiz PDF"
                        >
                          <Download className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => downloadFile(`/api/quizzes/${q.id}/export/json`, `quiz_${q.id}.json`)}
                          className="px-2 py-1.5 rounded-lg border border-slate-200 dark:border-zinc-700 hover:bg-slate-50 dark:hover:bg-zinc-800 font-mono text-[10px] cursor-pointer"
                          title="Download JSON"
                        >
                          JSON
                        </button>
                        <button
                          onClick={() => handleDelete(q.id)}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 cursor-pointer"
                          title="Delete quiz"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
