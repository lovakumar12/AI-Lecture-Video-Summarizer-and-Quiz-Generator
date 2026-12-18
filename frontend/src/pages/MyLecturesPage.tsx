import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Clock,
  Download,
  Eye,
  PlusCircle,
  Sparkles,
  Trash2,
  Video,
} from 'lucide-react';
import { api, downloadFile } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { Lecture } from '../types';
import { StatusBadge } from '../components/StatusBadge';

function formatDuration(seconds: number | null): string {
  if (!seconds) return '—';
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return h > 0 ? `${h}h ${m}m` : `${m}m ${s}s`;
}

export const MyLecturesPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const search = searchParams.get('search') || '';
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listLectures(search || undefined);
      setLectures(data);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load lectures', 'error');
    } finally {
      setLoading(false);
    }
  }, [search, showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleDelete = async (lec: Lecture) => {
    try {
      await api.deleteLecture(lec.id);
      setLectures((prev) => prev.filter((item) => item.id !== lec.id));
      showToast(`Deleted "${lec.title}".`, 'info');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">My Lectures</h1>
          <p className="text-sm text-slate-500 dark:text-zinc-400 mt-0.5">
            {search ? `Showing lectures matching "${search}"` : 'All uploaded and YouTube lectures in your library.'}
          </p>
        </div>
        <Link
          to="/new-lecture"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
        >
          <PlusCircle className="h-4 w-4" />
          New Lecture
        </Link>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-64 rounded-2xl bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 animate-pulse" />
          ))}
        </div>
      ) : lectures.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-12 text-center">
          <Video className="h-10 w-10 text-slate-300 dark:text-zinc-700 mx-auto mb-3" />
          <div className="text-sm font-semibold">No lectures found</div>
          <p className="text-xs text-slate-500 dark:text-zinc-400 mt-1 mb-4">
            Import a YouTube lecture or upload a media file to begin.
          </p>
          <Link
            to="/new-lecture"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold"
          >
            <PlusCircle className="h-4 w-4" /> Add Lecture
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {lectures.map((lec) => (
            <div
              key={lec.id}
              className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-hidden flex flex-col justify-between"
            >
              <div>
                <div className="relative h-40 bg-slate-100 dark:bg-zinc-800">
                  {lec.thumbnail_url ? (
                    <img src={lec.thumbnail_url} alt={lec.title} className="w-full h-full object-cover" />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center">
                      <Video className="h-10 w-10 text-slate-400" />
                    </div>
                  )}
                  <div className="absolute top-3 right-3">
                    <StatusBadge status={lec.status} />
                  </div>
                  <div className="absolute bottom-2.5 right-2.5 px-2 py-0.5 rounded bg-slate-900/75 text-white text-[11px] font-medium flex items-center gap-1">
                    <Clock className="h-3 w-3" /> {formatDuration(lec.duration_seconds)}
                  </div>
                </div>

                <div className="p-4 space-y-2">
                  <Link
                    to={`/lectures/${lec.id}`}
                    className="text-sm font-semibold hover:text-indigo-600 dark:hover:text-indigo-400 line-clamp-2"
                  >
                    {lec.title}
                  </Link>
                  <div className="text-xs text-slate-500 dark:text-zinc-400 flex items-center justify-between">
                    <span>{new Date(lec.created_at).toLocaleDateString()}</span>
                    <span>
                      {lec.summaries_count} summaries • {lec.quizzes_count} quizzes
                    </span>
                  </div>
                </div>
              </div>

              <div className="px-4 py-3 border-t border-slate-100 dark:border-zinc-800 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => navigate(`/lectures/${lec.id}`)}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-100 dark:bg-zinc-800 hover:bg-slate-200 dark:hover:bg-zinc-700 text-xs font-medium cursor-pointer"
                  >
                    <Eye className="h-3.5 w-3.5" /> View
                  </button>
                  {lec.has_transcript && (
                    <>
                      <button
                        onClick={() => navigate(`/quiz-generator?lectureId=${lec.id}`)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-indigo-50 dark:bg-indigo-950/50 text-indigo-700 dark:text-indigo-300 text-xs font-medium cursor-pointer"
                      >
                        <Sparkles className="h-3.5 w-3.5" /> Quiz
                      </button>
                      <button
                        onClick={() =>
                          downloadFile(`/api/transcription/${lec.id}/export.txt`, `lecture_${lec.id}_transcript.txt`)
                        }
                        className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-zinc-800 cursor-pointer"
                        title="Download transcript TXT"
                      >
                        <Download className="h-3.5 w-3.5" />
                      </button>
                    </>
                  )}
                </div>
                <button
                  onClick={() => handleDelete(lec)}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 cursor-pointer"
                  title="Delete lecture"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
