import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  BookOpen,
  Download,
  FileText,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { api, downloadFile } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { Lecture, Quiz, Summary, Transcript } from '../types';
import { StatusBadge } from '../components/StatusBadge';

export const LectureDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const lectureId = Number(id);
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [lecture, setLecture] = useState<Lecture | null>(null);
  const [transcript, setTranscript] = useState<Transcript | null>(null);
  const [summaries, setSummaries] = useState<Summary[]>([]);
  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [manualText, setManualText] = useState('');
  const [loading, setLoading] = useState(true);
  const [generatingSummary, setGeneratingSummary] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [lec, sums, qzs] = await Promise.all([
        api.getLecture(lectureId),
        api.listSummaries(lectureId),
        api.listQuizzes(lectureId),
      ]);
      setLecture(lec);
      setSummaries(sums);
      setQuizzes(qzs);
      if (lec.has_transcript) {
        const tr = await api.getTranscript(lectureId);
        setTranscript(tr);
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load lecture', 'error');
    } finally {
      setLoading(false);
    }
  }, [lectureId, showToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleQuickSummary = async () => {
    setGeneratingSummary(true);
    try {
      const s = await api.generateSummary({ lecture_id: lectureId, summary_type: 'detailed' });
      setSummaries((prev) => [s, ...prev]);
      showToast(`Generated Detailed Summary using ${s.provider_used} (${s.model_used}).`, 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Summary generation failed', 'error');
    } finally {
      setGeneratingSummary(false);
    }
  };

  const handleSaveManual = async () => {
    if (manualText.trim().length < 20) {
      showToast('Please enter at least 20 characters.', 'error');
      return;
    }
    try {
      const tr = await api.saveManualTranscript(lectureId, manualText);
      setTranscript(tr);
      await loadAll();
      showToast('Transcript saved!', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save transcript', 'error');
    }
  };

  const handleRetryTranscription = async () => {
    try {
      const tr = await api.triggerTranscription(lectureId);
      setTranscript(tr);
      await loadAll();
      showToast('Transcription completed!', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Transcription failed', 'error');
    }
  };

  if (loading || !lecture) {
    return <div className="text-sm text-slate-500 py-8">Loading lecture workspace...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <Link to="/lectures" className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-indigo-600">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to My Lectures
          </Link>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold tracking-tight">{lecture.title}</h1>
            <StatusBadge status={lecture.status} />
          </div>
          {lecture.channel_name && (
            <p className="text-xs text-slate-500 dark:text-zinc-400">Channel: {lecture.channel_name}</p>
          )}
        </div>

        {transcript && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleQuickSummary}
              disabled={generatingSummary}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              <FileText className="h-3.5 w-3.5" />
              {generatingSummary ? 'Summarizing...' : 'Generate Detailed Summary'}
            </button>
            <button
              onClick={() => navigate(`/quiz-generator?lectureId=${lecture.id}`)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-900 hover:bg-slate-50 text-xs font-semibold cursor-pointer"
            >
              <Sparkles className="h-3.5 w-3.5 text-indigo-500" />
              Generate Quiz
            </button>
            <button
              onClick={() => navigate(`/study-materials?lectureId=${lecture.id}`)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-900 hover:bg-slate-50 text-xs font-semibold cursor-pointer"
            >
              <BookOpen className="h-3.5 w-3.5 text-emerald-500" />
              Study Materials
            </button>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Transcript Column */}
        <div className="lg:col-span-2 rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">
              Lecture Transcript {transcript && `(${transcript.word_count} words • ${transcript.source})`}
            </h2>
            {transcript ? (
              <button
                onClick={() =>
                  downloadFile(`/api/transcription/${lecture.id}/export.txt`, `lecture_${lecture.id}_transcript.txt`)
                }
                className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" /> Export TXT
              </button>
            ) : (
              <button
                onClick={handleRetryTranscription}
                className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline cursor-pointer"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Retry Auto-Transcription
              </button>
            )}
          </div>

          {transcript ? (
            <div className="max-h-[520px] overflow-y-auto space-y-2.5 pr-2">
              {transcript.segments.map((seg, idx) => (
                <div key={idx} className="flex items-start gap-3 text-xs leading-relaxed">
                  <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-zinc-800 text-indigo-600 dark:text-indigo-400 shrink-0">
                    {seg.timestamp}
                  </span>
                  <span className="text-slate-700 dark:text-zinc-300">{seg.text}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-xs text-amber-700 dark:text-amber-300">
                {lecture.status_message || 'Transcript is not yet available. Paste transcript text below or retry transcription.'}
              </p>
              <textarea
                rows={8}
                value={manualText}
                onChange={(e) => setManualText(e.target.value)}
                placeholder="Paste lecture transcript here..."
                className="w-full p-3 text-xs rounded-lg border border-slate-200 dark:border-zinc-700 bg-slate-50 dark:bg-zinc-800"
              />
              <button
                onClick={handleSaveManual}
                className="px-4 py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold cursor-pointer"
              >
                Save Manual Transcript
              </button>
            </div>
          )}
        </div>

        {/* Linked Summaries & Quizzes */}
        <div className="space-y-5">
          <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5 space-y-3">
            <h3 className="text-sm font-semibold">Saved Summaries ({summaries.length})</h3>
            {summaries.length === 0 ? (
              <p className="text-xs text-slate-500">No summaries yet.</p>
            ) : (
              <div className="space-y-2">
                {summaries.map((s) => (
                  <div
                    key={s.id}
                    className="p-3 rounded-xl bg-slate-50 dark:bg-zinc-800/70 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <Link
                        to={`/summaries?summaryId=${s.id}`}
                        className="text-xs font-semibold hover:text-indigo-600 block truncate"
                      >
                        {s.summary_type_label}
                      </Link>
                      <div className="text-[11px] text-slate-400">
                        {s.provider_used} • {s.model_used}
                      </div>
                    </div>
                    <button
                      onClick={() => downloadFile(`/api/summaries/${s.id}/export/pdf`, `summary_${s.id}.pdf`)}
                      className="p-1.5 rounded hover:bg-slate-200 dark:hover:bg-zinc-700 cursor-pointer"
                      title="Export PDF"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5 space-y-3">
            <h3 className="text-sm font-semibold">Generated Quizzes ({quizzes.length})</h3>
            {quizzes.length === 0 ? (
              <p className="text-xs text-slate-500">No quizzes yet.</p>
            ) : (
              <div className="space-y-2">
                {quizzes.map((q) => (
                  <Link
                    key={q.id}
                    to={`/quizzes/${q.id}`}
                    className="block p-3 rounded-xl bg-slate-50 dark:bg-zinc-800/70 hover:bg-indigo-50/60 dark:hover:bg-indigo-950/30"
                  >
                    <div className="text-xs font-semibold">{q.num_questions} Questions ({q.difficulty})</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      {q.latest_score !== null ? `Latest score: ${q.latest_score}%` : 'Not attempted yet'}
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
