import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { BookOpen, Download, RotateCw, Sparkles, Trash2 } from 'lucide-react';
import { api, downloadFile } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { Lecture, StudyMaterial } from '../types';

const MATERIAL_TYPES = [
  { id: 'flashcards', label: 'Interactive Flashcards' },
  { id: 'lecture_notes', label: 'Structured Lecture Notes' },
  { id: 'important_questions', label: 'Important Questions & Answers' },
  { id: 'revision_notes', label: 'Revision Cheat Sheet' },
  { id: 'glossary', label: 'Concept Glossary' },
  { id: 'topic_explanations', label: 'Topic-wise Explanations' },
  { id: 'exam_prep', label: 'Exam Preparation Material' },
];

export const StudyMaterialsPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialLectureId = Number(searchParams.get('lectureId')) || '';
  const { showToast } = useToast();

  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [materials, setMaterials] = useState<StudyMaterial[]>([]);
  const [lectureId, setLectureId] = useState<number | ''>(initialLectureId);
  const [materialType, setMaterialType] = useState('flashcards');
  const [active, setActive] = useState<StudyMaterial | null>(null);
  const [flippedCards, setFlippedCards] = useState<Record<number, boolean>>({});
  const [generating, setGenerating] = useState(false);

  const load = useCallback(async () => {
    try {
      const [lecs, mats] = await Promise.all([api.listLectures(), api.listStudyMaterials()]);
      const ready = lecs.filter((l) => l.has_transcript);
      setLectures(ready);
      if (!lectureId && ready.length) setLectureId(ready[0].id);
      setMaterials(mats);
      if (!active && mats.length) setActive(mats[0]);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load study materials', 'error');
    }
  }, [active, lectureId, showToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lectureId) return;
    setGenerating(true);
    try {
      const created = await api.generateStudyMaterial({
        lecture_id: Number(lectureId),
        material_type: materialType,
      });
      setMaterials((prev) => [created, ...prev]);
      setActive(created);
      setFlippedCards({});
      showToast(`Generated ${created.material_type_label}!`, 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Generation failed', 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleDelete = async (id: number) => {
    await api.deleteStudyMaterial(id);
    const next = materials.filter((m) => m.id !== id);
    setMaterials(next);
    if (active?.id === id) setActive(next[0] || null);
  };

  const renderContent = (mat: StudyMaterial) => {
    const content = mat.content;
    if (mat.material_type === 'flashcards' && Array.isArray(content.cards)) {
      const cards = content.cards as Array<{ front: string; back: string; topic?: string; hint?: string }>;
      return (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {cards.map((card, idx) => {
            const isFlipped = Boolean(flippedCards[idx]);
            return (
              <div
                key={idx}
                onClick={() => setFlippedCards((prev) => ({ ...prev, [idx]: !prev[idx] }))}
                className={`min-h-40 rounded-2xl border p-5 cursor-pointer transition-all flex flex-col justify-between ${
                  isFlipped
                    ? 'bg-indigo-600 text-white border-indigo-600'
                    : 'bg-slate-50 dark:bg-zinc-800/70 border-slate-200 dark:border-zinc-700'
                }`}
              >
                <div className="flex items-center justify-between text-[11px] opacity-75">
                  <span>{card.topic || `Card ${idx + 1}`}</span>
                  <span className="inline-flex items-center gap-1">
                    <RotateCw className="h-3 w-3" /> {isFlipped ? 'Answer' : 'Click to flip'}
                  </span>
                </div>
                <div className="text-sm font-medium my-3 leading-relaxed">
                  {isFlipped ? card.back : card.front}
                </div>
                {!isFlipped && card.hint && (
                  <div className="text-[11px] opacity-70">Hint: {card.hint}</div>
                )}
              </div>
            );
          })}
        </div>
      );
    }

    return (
      <div className="space-y-4">
        {Object.entries(content).map(([key, val]) => (
          <div key={key} className="space-y-2">
            <h3 className="text-sm font-semibold text-indigo-600 dark:text-indigo-400 capitalize">
              {key.replace(/_/g, ' ')}
            </h3>
            {Array.isArray(val) ? (
              <div className="space-y-2">
                {val.map((item, idx) => (
                  <div
                    key={idx}
                    className="p-3.5 rounded-xl bg-slate-50 dark:bg-zinc-800/60 text-xs leading-relaxed"
                  >
                    {typeof item === 'object' && item !== null ? (
                      <div className="space-y-1">
                        {Object.entries(item as Record<string, unknown>).map(([ik, iv]) => (
                          <div key={ik}>
                            <strong className="capitalize">{ik.replace(/_/g, ' ')}: </strong>
                            <span>{Array.isArray(iv) ? iv.join('; ') : String(iv)}</span>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <span>• {String(item)}</span>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-600 dark:text-zinc-300">{String(val)}</p>
            )}
          </div>
        ))}
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Study Materials</h1>
        <p className="text-sm text-slate-500 dark:text-zinc-400 mt-1">
          Create interactive flashcards, lecture notes, glossaries, revision sheets, and exam prep guides.
        </p>
      </div>

      <form
        onSubmit={handleGenerate}
        className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-5 grid grid-cols-1 md:grid-cols-3 gap-4 items-end"
      >
        <div>
          <label className="block text-xs font-medium mb-1.5">Lecture</label>
          <select
            value={lectureId}
            onChange={(e) => setLectureId(Number(e.target.value))}
            className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
          >
            {lectures.length === 0 && <option value="">No transcribed lectures</option>}
            {lectures.map((l) => (
              <option key={l.id} value={l.id}>
                {l.title}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium mb-1.5">Material Type</label>
          <select
            value={materialType}
            onChange={(e) => setMaterialType(e.target.value)}
            className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
          >
            {MATERIAL_TYPES.map((mt) => (
              <option key={mt.id} value={mt.id}>
                {mt.label}
              </option>
            ))}
          </select>
        </div>

        <button
          type="submit"
          disabled={generating || !lectureId}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4" />
          {generating ? 'Generating...' : 'Generate Study Material'}
        </button>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-4 space-y-2 h-fit">
          <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider px-1 mb-2">
            Saved Materials ({materials.length})
          </div>
          {materials.map((m) => (
            <div
              key={m.id}
              onClick={() => {
                setActive(m);
                setFlippedCards({});
              }}
              className={`p-3 rounded-xl cursor-pointer flex items-start justify-between gap-2 ${
                active?.id === m.id
                  ? 'bg-indigo-50 dark:bg-indigo-950/50 border border-indigo-200 dark:border-indigo-800'
                  : 'hover:bg-slate-50 dark:hover:bg-zinc-800/60'
              }`}
            >
              <div className="min-w-0">
                <div className="text-xs font-semibold truncate">{m.material_type_label}</div>
                <div className="text-[11px] text-slate-500 truncate mt-0.5">{m.lecture_title}</div>
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  handleDelete(m.id);
                }}
                className="text-slate-400 hover:text-rose-500"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>

        <div className="lg:col-span-3 rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6">
          {!active ? (
            <div className="py-16 text-center text-slate-400">
              <BookOpen className="h-10 w-10 mx-auto mb-2 opacity-60" />
              <div className="text-sm font-medium">Select or generate a study material</div>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-100 dark:border-zinc-800">
                <div>
                  <h2 className="text-lg font-bold">{active.title}</h2>
                  <div className="text-xs text-slate-500 mt-0.5">
                    {active.provider_used} • {active.model_used}
                  </div>
                </div>
                <button
                  onClick={() =>
                    downloadFile(`/api/study-materials/${active.id}/export/pdf`, `study_material_${active.id}.pdf`)
                  }
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 text-xs font-semibold cursor-pointer"
                >
                  <Download className="h-4 w-4" /> Export PDF
                </button>
              </div>
              {renderContent(active)}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
