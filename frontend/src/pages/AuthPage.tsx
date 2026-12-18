import React, { useState } from 'react';
import { GraduationCap, ShieldCheck, Sparkles, Video, FileCheck2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export const AuthPage: React.FC = () => {
  const { login, register } = useAuth();
  const { showToast } = useToast();

  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState('educator');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(email, password);
        showToast('Welcome back to AI Lecture Intelligence!', 'success');
      } else {
        await register(email, fullName, password, role);
        showToast('Account created! Configure your free-tier AI keys in Settings.', 'success');
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Authentication failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-slate-50 dark:bg-zinc-950">
      {/* Left Brand Column */}
      <div className="hidden lg:flex flex-col justify-between p-12 bg-gradient-to-br from-indigo-600 via-indigo-700 to-slate-900 text-white">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-white/15 backdrop-blur flex items-center justify-center">
            <GraduationCap className="h-6 w-6" />
          </div>
          <div>
            <div className="text-lg font-semibold">AI Lecture Intelligence</div>
            <div className="text-xs text-indigo-200">Video Summarizer &amp; Quiz Generator</div>
          </div>
        </div>

        <div className="space-y-6 max-w-md">
          <h1 className="text-3xl font-bold leading-tight">
            Turn any educational lecture into structured notes, flashcards &amp; adaptive quizzes.
          </h1>
          <div className="space-y-4 text-sm text-indigo-100">
            <div className="flex items-start gap-3">
              <Sparkles className="h-5 w-5 text-indigo-300 shrink-0 mt-0.5" />
              <span>
                <strong>Multi-Provider Free-Tier Engine:</strong> Gemini, Groq Cloud, OpenRouter (:free),
                Hugging Face, Cloudflare Workers AI, and NVIDIA NIM with automatic fallback.
              </span>
            </div>
            <div className="flex items-start gap-3">
              <Video className="h-5 w-5 text-indigo-300 shrink-0 mt-0.5" />
              <span>
                <strong>YouTube &amp; Media Uploads:</strong> Captions extraction, FFmpeg audio processing,
                and Groq Whisper speech-to-text.
              </span>
            </div>
            <div className="flex items-start gap-3">
              <FileCheck2 className="h-5 w-5 text-indigo-300 shrink-0 mt-0.5" />
              <span>
                <strong>Zero-Cost &amp; Encrypted Keys:</strong> API keys are encrypted at rest on the backend
                and never exposed to the browser.
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs text-indigo-200">
          <ShieldCheck className="h-4 w-4" />
          <span>₹0 API spend target • Free-Only routing enabled by default</span>
        </div>
      </div>

      {/* Right Form Column */}
      <div className="flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md bg-white dark:bg-zinc-900 border border-slate-200 dark:border-zinc-800 rounded-2xl p-8 shadow-sm">
          <div className="mb-6">
            <h2 className="text-xl font-semibold tracking-tight">
              {mode === 'login' ? 'Sign in to your workspace' : 'Create your educator or student account'}
            </h2>
            <p className="text-sm text-slate-500 dark:text-zinc-400 mt-1">
              {mode === 'login'
                ? 'Access your lectures, AI summaries, quizzes, and encrypted provider keys.'
                : 'Start summarizing lectures and generating quizzes with your own free-tier keys.'}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-slate-100 dark:bg-zinc-800 mb-6">
            <button
              type="button"
              onClick={() => setMode('login')}
              className={`py-2 text-xs font-semibold rounded-lg transition-colors ${
                mode === 'login'
                  ? 'bg-white dark:bg-zinc-900 text-slate-900 dark:text-white shadow-xs'
                  : 'text-slate-500 dark:text-zinc-400'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode('register')}
              className={`py-2 text-xs font-semibold rounded-lg transition-colors ${
                mode === 'register'
                  ? 'bg-white dark:bg-zinc-900 text-slate-900 dark:text-white shadow-xs'
                  : 'text-slate-500 dark:text-zinc-400'
              }`}
            >
              Register
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <>
                <div>
                  <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300 mb-1.5">
                    Full Name
                  </label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Dr. Ananya Rao"
                    className="w-full px-3.5 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300 mb-1.5">
                    Role
                  </label>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value)}
                    className="w-full px-3.5 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
                  >
                    <option value="student">Student</option>
                    <option value="educator">Educator / Faculty</option>
                    <option value="trainer">Corporate / Technical Trainer</option>
                  </select>
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300 mb-1.5">
                Email Address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@university.edu"
                className="w-full px-3.5 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300 mb-1.5">
                Password {mode === 'register' && <span className="text-slate-400">(min 8 chars)</span>}
              </label>
              <input
                type="password"
                required
                minLength={mode === 'register' ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3.5 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold transition-colors cursor-pointer"
            >
              {submitting ? 'Please wait...' : mode === 'login' ? 'Sign In' : 'Create Account'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
