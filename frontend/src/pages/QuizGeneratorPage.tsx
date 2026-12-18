import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Sparkles } from 'lucide-react';
import { api } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { Lecture } from '../types';

export const QuizGeneratorPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialLectureId = Number(searchParams.get('lectureId')) || '';
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [lectureId, setLectureId] = useState<number | ''>(initialLectureId);
  const [numQuestions, setNumQuestions] = useState(10);
  const [difficulty, setDifficulty] = useState('mixed');
  const [questionType, setQuestionType] = useState('mcq');
  const [topicsInput, setTopicsInput] = useState('');
  const [language, setLanguage] = useState('English');
  const [showExplanations, setShowExplanations] = useState(true);
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    api.listLectures().then((data) => {
      const ready = data.filter((l) => l.has_transcript);
      setLectures(ready);
      if (!lectureId && ready.length) {
        setLectureId(ready[0].id);
      }
    });
  }, [lectureId]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lectureId) return;
    setGenerating(true);
    try {
      const topics = topicsInput
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean);
      const quiz = await api.generateQuiz({
        lecture_id: Number(lectureId),
        num_questions: numQuestions,
        difficulty,
        question_type: questionType,
        topics: topics.length ? topics : undefined,
        language,
        show_explanations: showExplanations,
      });
      showToast(`Quiz ready (${quiz.num_questions} questions via ${quiz.provider_used})!`, 'success');
      navigate(`/quizzes/${quiz.id}`);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Quiz generation failed', 'error');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">AI Quiz Generator</h1>
        <p className="text-sm text-slate-500 dark:text-zinc-400 mt-1">
          Generate lecture-grounded MCQs, True/False, Fill-in-the-blank, Short Answer, and Conceptual assessments.
        </p>
      </div>

      <form
        onSubmit={handleGenerate}
        className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6 space-y-5"
      >
        <div>
          <label className="block text-xs font-medium mb-1.5">Target Lecture</label>
          <select
            value={lectureId}
            onChange={(e) => setLectureId(Number(e.target.value))}
            required
            className="w-full px-3.5 py-2.5 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
          >
            {lectures.length === 0 && <option value="">No transcribed lectures available</option>}
            {lectures.map((l) => (
              <option key={l.id} value={l.id}>
                {l.title}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-medium mb-1.5">Number of Questions</label>
            <input
              type="number"
              min={1}
              max={50}
              value={numQuestions}
              onChange={(e) => setNumQuestions(Math.min(50, Math.max(1, Number(e.target.value))))}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
            />
          </div>

          <div>
            <label className="block text-xs font-medium mb-1.5">Difficulty Level</label>
            <select
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
            >
              <option value="mixed">Mixed (Easy, Medium &amp; Hard)</option>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium mb-1.5">Question Type</label>
            <select
              value={questionType}
              onChange={(e) => setQuestionType(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
            >
              <option value="mcq">Multiple Choice (MCQ)</option>
              <option value="true_false">True or False</option>
              <option value="fill_in_blank">Fill in the Blanks</option>
              <option value="short_answer">Short Answer</option>
              <option value="conceptual">Conceptual Questions</option>
              <option value="mixed">Mixed Question Types</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium mb-1.5">Topics Filter (Optional, comma-separated)</label>
            <input
              type="text"
              value={topicsInput}
              onChange={(e) => setTopicsInput(e.target.value)}
              placeholder="e.g., Backpropagation, Gradient Descent"
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1.5">Language</label>
            <input
              type="text"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
            />
          </div>
        </div>

        <label className="flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-zinc-300 cursor-pointer">
          <input
            type="checkbox"
            checked={showExplanations}
            onChange={(e) => setShowExplanations(e.target.checked)}
            className="h-4 w-4 accent-indigo-600"
          />
          Include detailed answer explanations after submission
        </label>

        <div className="flex justify-end pt-2">
          <button
            type="submit"
            disabled={generating || !lectureId}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
          >
            <Sparkles className="h-4 w-4" />
            {generating ? 'Generating & Validating Questions...' : 'Generate Interactive Quiz'}
          </button>
        </div>
      </form>
    </div>
  );
};
