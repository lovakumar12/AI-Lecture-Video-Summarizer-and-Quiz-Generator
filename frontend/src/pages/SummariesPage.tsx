import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Download, FileText, Sparkles, Trash2 } from 'lucide-react';
import { api, downloadFile } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { Lecture, Summary } from '../types';

const SUMMARY_TYPES = [
  { id: 'quick', label: 'Quick Summary' },
  { id: 'detailed', label: 'Detailed Summary' },
  { id: 'topic_wise', label: 'Topic-wise Summary' },
  { id: 'chapter_wise', label: 'Chapter-wise Summary' },
  { id: 'beginner', label: 'Beginner-friendly Explanation' },
  { id: 'technical', label: 'Technical Summary' },
  { id: 'exam_prep', label: 'Exam Preparation Notes' },
];

export const SummariesPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialId = Number(searchParams.get('summaryId')) || null;
  const { showToast } = useToast();

  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [summaries, setSummaries] = useState<Summary[]>([]);
  const [selectedLectureId, setSelectedLectureId] = useState<number | ''>('');
  const [summaryType, setSummaryType] = useState('detailed');
  const [activeSummary, setActiveSummary] = useState<Summary | null>(null);
  const [generating, setGenerating] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [lecs, sums] = await Promise.all([api.listLectures(), api.listSummaries()]);
      const readyLecs = lecs.filter((l) => l.has_transcript);
      setLectures(readyLecs);
      if (readyLecs.length && !selectedLectureId) {
        setSelectedLectureId(readyLecs[0].id);
      }
      setSummaries(sums);
      if (initialId) {
        const match = sums.find((s) => s.id === initialId);
        if (match) setActiveSummary(match);
      } else if (sums.length && !activeSummary) {
        setActiveSummary(sums[0]);
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load summaries', 'error');
    }
  }, [activeSummary, initialId, selectedLectureId, showToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedLectureId) return;
    setGenerating(true);
    try {
      const created = await api.generateSummary({
        lecture_id: Number(selectedLectureId),
        summary_type: summaryType,
      });
      setSummaries((prev) => [created, ...prev]);
      setActiveSummary(created);
      showToast(`Generated ${created.summary_type_label} via ${created.provider_used}!`, 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Summary generation failed', 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.deleteSummary(id);
      const next = summaries.filter((s) => s.id !== id);
      setSummaries(next);
      if (activeSummary?.id === id) setActiveSummary(next[0] || null);
      showToast('Summary deleted.', 'info');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">AI Summaries</h1>
        <p className="text-sm text-slate-500 dark:text-zinc-400 mt-1">
          Chunk-aware structured lecture summaries with definitions, key concepts, examples, formulas, and PDF export.
        </p>
      </div>

      {/* Generator Bar */}
      <form
        onSubmit={handleGenerate}
        className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5 grid grid-cols-1 md:grid-cols-3 gap-4 items-end"
      >
        <div>
          <label className="block text-xs font-medium mb-1.5">Select Lecture</label>
          <select
            value={selectedLectureId}
            onChange={(e) => setSelectedLectureId(Number(e.target.value))}
            className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
          >
            {lectures.length === 0 && <option value="">No transcribed lectures yet</option>}
            {lectures.map((l) => (
              <option key={l.id} value={l.id}>
                {l.title}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium mb-1.5">Summary Style</label>
          <select
            value={summaryType}
            onChange={(e) => setSummaryType(e.target.value)}
            className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
          >
            {SUMMARY_TYPES.map((st) => (
              <option key={st.id} value={st.id}>
                {st.label}
              </option>
            ))}
          </select>
        </div>
        <button
          type="submit"
          disabled={generating || !selectedLectureId}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4" />
          {generating ? 'Generating Summary...' : 'Generate AI Summary'}
        </button>
      </form>

      {/* Split View: Saved list + Structured Viewer */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-4 space-y-2 h-fit">
          <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider px-1 mb-2">
            Saved Summaries ({summaries.length})
          </div>
          {summaries.length === 0 ? (
            <p className="text-xs text-slate-400 p-2">Generate your first summary above.</p>
          ) : (
            summaries.map((s) => (
              <div
                key={s.id}
                onClick={() => setActiveSummary(s)}
                className={`p-3 rounded-xl cursor-pointer transition-colors flex items-start justify-between gap-2 ${
                  activeSummary?.id === s.id
                    ? 'bg-indigo-50 dark:bg-indigo-950/50 border border-indigo-200 dark:border-indigo-800'
                    : 'hover:bg-slate-50 dark:hover:bg-zinc-800/60'
                }`}
              >
                <div className="min-w-0">
                  <div className="text-xs font-semibold truncate">{s.summary_type_label}</div>
                  <div className="text-[11px] text-slate-500 truncate mt-0.5">{s.lecture_title}</div>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    handleDelete(s.id);
                  }}
                  className="text-slate-400 hover:text-rose-500 p-0.5"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>

        <div className="lg:col-span-3 rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6">
          {!activeSummary ? (
            <div className="py-16 text-center text-slate-400">
              <FileText className="h-10 w-10 mx-auto mb-2 opacity-60" />
              <div className="text-sm font-medium">Select or generate a summary to inspect it</div>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-slate-100 dark:border-zinc-800">
                <div>
                  <span className="inline-block text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-indigo-50 dark:bg-indigo-950/50 text-indigo-700 dark:text-indigo-300 mb-2">
                    {activeSummary.summary_type_label}
                  </span>
                  <h2 className="text-xl font-bold">{activeSummary.content.lecture_title || activeSummary.title}</h2>
                  <p className="text-xs text-slate-500 mt-1">
                    Generated via <span className="font-mono">{activeSummary.provider_used}</span> ({activeSummary.model_used})
                  </p>
                </div>
                <button
                  onClick={() =>
                    downloadFile(`/api/summaries/${activeSummary.id}/export/pdf`, `summary_${activeSummary.id}.pdf`)
                  }
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 hover:bg-slate-50 dark:hover:bg-zinc-800 text-xs font-semibold cursor-pointer"
                >
                  <Download className="h-4 w-4" /> Export PDF
                </button>
              </div>

              {activeSummary.content.introduction && (
                <section className="space-y-1.5">
                  <h3 className="text-sm font-semibold text-indigo-600 dark:text-indigo-400">Introduction</h3>
                  <p className="text-sm text-slate-700 dark:text-zinc-300 leading-relaxed">
                    {activeSummary.content.introduction}
                  </p>
                </section>
              )}

              {activeSummary.content.main_topics?.length > 0 && (
                <section className="space-y-3">
                  <h3 className="text-sm font-semibold text-indigo-600 dark:text-indigo-400">Main Topics</h3>
                  <div className="space-y-3">
                    {activeSummary.content.main_topics.map((t, idx) => (
                      <div key={idx} className="p-4 rounded-xl bg-slate-50 dark:bg-zinc-800/60 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <div className="text-sm font-semibold">{t.title}</div>
                          {t.timestamp_range && (
                            <span className="font-mono text-[11px] text-indigo-600 dark:text-indigo-400">
                              {t.timestamp_range}
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-600 dark:text-zinc-300 leading-relaxed">{t.summary}</p>
                        {t.subtopics && t.subtopics.length > 0 && (
                          <ul className="list-disc pl-5 text-xs text-slate-600 dark:text-zinc-300 space-y-0.5 pt-1">
                            {t.subtopics.map((sub, si) => (
                              <li key={si}>{sub}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {activeSummary.content.important_definitions?.length > 0 && (
                <section className="space-y-2">
                  <h3 className="text-sm font-semibold text-indigo-600 dark:text-indigo-400">Important Definitions</h3>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {activeSummary.content.important_definitions.map((d, idx) => (
                      <div key={idx} className="p-3 rounded-xl border border-slate-200 dark:border-zinc-800 text-xs">
                        <div className="font-semibold">{d.term}</div>
                        <div className="text-slate-600 dark:text-zinc-400 mt-1">{d.definition}</div>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {activeSummary.content.key_concepts?.length > 0 && (
                <section className="space-y-2">
                  <h3 className="text-sm font-semibold text-indigo-600 dark:text-indigo-400">Key Concepts</h3>
                  <ul className="space-y-2 text-xs">
                    {activeSummary.content.key_concepts.map((c, idx) => (
                      <li key={idx} className="p-3 rounded-xl bg-slate-50 dark:bg-zinc-800/60">
                        <span className="font-semibold">{c.concept}: </span>
                        <span className="text-slate-600 dark:text-zinc-300">{c.explanation}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {activeSummary.content.examples_mentioned?.length > 0 && (
                <section className="space-y-2">
                  <h3 className="text-sm font-semibold text-indigo-600 dark:text-indigo-400">Examples Mentioned</h3>
                  <ul className="space-y-1.5 text-xs list-disc pl-5 text-slate-700 dark:text-zinc-300">
                    {activeSummary.content.examples_mentioned.map((ex, idx) => (
                      <li key={idx}>
                        <strong>{ex.example}:</strong> {ex.context}
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {activeSummary.content.important_formulas?.length > 0 && (
                <section className="space-y-2">
                  <h3 className="text-sm font-semibold text-indigo-600 dark:text-indigo-400">Important Formulas</h3>
                  <div className="space-y-2">
                    {activeSummary.content.important_formulas.map((f, idx) => (
                      <div key={idx} className="p-3 rounded-xl border border-slate-200 dark:border-zinc-800 text-xs">
                        <div className="font-semibold">{f.name}</div>
                        <div className="font-mono text-indigo-600 dark:text-indigo-400 my-1">{f.formula}</div>
                        <div className="text-slate-500">{f.meaning}</div>
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {activeSummary.content.key_takeaways?.length > 0 && (
                <section className="space-y-2">
                  <h3 className="text-sm font-semibold text-indigo-600 dark:text-indigo-400">Key Takeaways</h3>
                  <ul className="space-y-1.5 text-xs list-disc pl-5 text-slate-700 dark:text-zinc-300">
                    {activeSummary.content.key_takeaways.map((tk, idx) => (
                      <li key={idx}>{tk}</li>
                    ))}
                  </ul>
                </section>
              )}

              {activeSummary.content.final_conclusion && (
                <section className="p-4 rounded-xl bg-indigo-50/70 dark:bg-indigo-950/30 border border-indigo-100 dark:border-indigo-900">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-indigo-700 dark:text-indigo-300 mb-1">
                    Final Conclusion
                  </h3>
                  <p className="text-sm text-slate-700 dark:text-zinc-200 leading-relaxed">
                    {activeSummary.content.final_conclusion}
                  </p>
                </section>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
