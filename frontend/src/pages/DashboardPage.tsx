import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  BookOpen,
  FileText,
  HelpCircle,
  ListChecks,
  PlusCircle,
  Settings,
  ShieldCheck,
  Video,
} from 'lucide-react';
import { api } from '../services/api';
import type { AnalyticsOverview, Lecture } from '../types';
import { StatusBadge } from '../components/StatusBadge';

export const DashboardPage: React.FC = () => {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([api.getAnalyticsOverview(), api.listLectures()])
      .then(([ov, lecs]) => {
        setOverview(ov);
        setLectures(lecs.slice(0, 5));
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-8 w-64 bg-slate-200 dark:bg-zinc-800 rounded-lg animate-pulse" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 rounded-xl bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  const totals = overview?.totals || {
    lectures: 0,
    summaries: 0,
    quizzes: 0,
    questions: 0,
    study_materials: 0,
    average_quiz_score: null,
  };
  const connectedCount = overview?.provider_health.filter((p) => p.status === 'connected').length || 0;

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
          <p className="text-sm text-slate-500 dark:text-zinc-400 mt-0.5">
            Overview of your lectures, AI summaries, generated quizzes, and free-tier provider health.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Link
            to="/settings"
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-900 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-zinc-800"
          >
            <Settings className="h-4 w-4 text-slate-500" />
            Providers ({connectedCount}/6)
          </Link>
          <Link
            to="/new-lecture"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-xs"
          >
            <PlusCircle className="h-4 w-4" />
            New Lecture
          </Link>
        </div>
      </div>

      {/* Onboarding Banner when no providers are connected */}
      {connectedCount === 0 && (
        <div className="rounded-xl border border-amber-200 dark:border-amber-900/60 bg-amber-50/70 dark:bg-amber-950/30 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <ShieldCheck className="h-5 w-5 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
            <div>
              <div className="text-sm font-semibold text-amber-900 dark:text-amber-200">
                Configure your free-tier AI provider keys
              </div>
              <p className="text-xs text-amber-800/80 dark:text-amber-300/80 mt-0.5">
                Add at least one API key (e.g., Google Gemini or Groq Cloud) in Settings to unlock AI summarization, Whisper STT, and quiz generation.
              </p>
            </div>
          </div>
          <Link
            to="/settings"
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold shrink-0"
          >
            Open Settings <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500 dark:text-zinc-400">Lectures Processed</span>
            <Video className="h-4 w-4 text-indigo-500" />
          </div>
          <div className="text-2xl font-bold mt-2">{totals.lectures}</div>
          <div className="text-xs text-slate-500 dark:text-zinc-400 mt-1">
            {totals.study_materials} study materials saved
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500 dark:text-zinc-400">AI Summaries</span>
            <FileText className="h-4 w-4 text-emerald-500" />
          </div>
          <div className="text-2xl font-bold mt-2">{totals.summaries}</div>
          <div className="text-xs text-slate-500 dark:text-zinc-400 mt-1">7 structured note formats</div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500 dark:text-zinc-400">Quizzes Generated</span>
            <ListChecks className="h-4 w-4 text-blue-500" />
          </div>
          <div className="text-2xl font-bold mt-2">{totals.quizzes}</div>
          <div className="text-xs text-slate-500 dark:text-zinc-400 mt-1">
            {totals.average_quiz_score !== null ? `Avg score: ${totals.average_quiz_score}%` : 'No attempts yet'}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500 dark:text-zinc-400">Questions Created</span>
            <HelpCircle className="h-4 w-4 text-violet-500" />
          </div>
          <div className="text-2xl font-bold mt-2">{totals.questions}</div>
          <div className="text-xs text-slate-500 dark:text-zinc-400 mt-1">Easy, Medium &amp; Hard levels</div>
        </div>
      </div>

      {/* Main Grid: Recent Lectures + Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold">Recent Lectures</h2>
            <Link to="/lectures" className="text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline">
              View all
            </Link>
          </div>

          {lectures.length === 0 ? (
            <div className="py-12 text-center">
              <BookOpen className="h-10 w-10 text-slate-300 dark:text-zinc-700 mx-auto mb-3" />
              <div className="text-sm font-medium">No lectures yet</div>
              <p className="text-xs text-slate-500 dark:text-zinc-400 mt-1 mb-4">
                Paste a YouTube lecture link or upload an MP4/MP3 to get started.
              </p>
              <Link
                to="/new-lecture"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700"
              >
                <PlusCircle className="h-4 w-4" />
                Add Your First Lecture
              </Link>
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-zinc-800">
              {lectures.map((lec) => (
                <div key={lec.id} className="py-3 flex items-center justify-between gap-4">
                  <div className="flex items-center gap-3 min-w-0">
                    {lec.thumbnail_url ? (
                      <img
                        src={lec.thumbnail_url}
                        alt={lec.title}
                        className="h-11 w-16 rounded-md object-cover bg-slate-100 shrink-0"
                      />
                    ) : (
                      <div className="h-11 w-16 rounded-md bg-slate-100 dark:bg-zinc-800 flex items-center justify-center shrink-0">
                        <Video className="h-4 w-4 text-slate-400" />
                      </div>
                    )}
                    <div className="min-w-0">
                      <Link
                        to={`/lectures/${lec.id}`}
                        className="text-sm font-medium hover:text-indigo-600 dark:hover:text-indigo-400 truncate block"
                      >
                        {lec.title}
                      </Link>
                      <div className="text-xs text-slate-500 dark:text-zinc-400 mt-0.5">
                        {lec.summaries_count} summaries • {lec.quizzes_count} quizzes
                      </div>
                    </div>
                  </div>
                  <StatusBadge status={lec.status} />
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5">
          <h2 className="text-sm font-semibold mb-4">Recent Activity</h2>
          {!overview?.recent_activity.length ? (
            <p className="text-xs text-slate-500 dark:text-zinc-400 py-8 text-center">
              Your recent lecture processing and quiz attempts will appear here.
            </p>
          ) : (
            <div className="space-y-3">
              {overview.recent_activity.map((act, idx) => (
                <div key={`${act.kind}-${act.id}-${idx}`} className="flex items-start justify-between gap-2 text-xs">
                  <div className="min-w-0">
                    <div className="font-medium truncate">{act.title}</div>
                    <div className="text-slate-400 mt-0.5">
                      {new Date(act.timestamp).toLocaleString()}
                    </div>
                  </div>
                  <StatusBadge status={act.status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
