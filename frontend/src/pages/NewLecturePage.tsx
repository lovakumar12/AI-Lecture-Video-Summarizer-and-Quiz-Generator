import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  CheckCircle2,
  Clock,
  FileAudio,
  Link2,
  Loader2,
  UploadCloud,
  Youtube,
  AlertTriangle,
} from 'lucide-react';
import { api } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { Lecture } from '../types';
import { StatusBadge } from '../components/StatusBadge';

const ALLOWED_EXTS = ['.mp4', '.mov', '.webm', '.mp3', '.wav', '.m4a'];

function formatDuration(seconds: number | null): string {
  if (!seconds) return 'Unknown';
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = seconds % 60;
  if (hrs > 0) return `${hrs}h ${mins}m`;
  return `${mins}m ${secs}s`;
}

export const NewLecturePage: React.FC = () => {
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [tab, setTab] = useState<'youtube' | 'upload'>('youtube');

  // YouTube state
  const [ytUrl, setYtUrl] = useState('');
  const [ytLang, setYtLang] = useState('');
  const [previewing, setPreviewing] = useState(false);
  const [preview, setPreview] = useState<{
    video_id: string;
    title: string;
    channel_name: string | null;
    thumbnail_url: string | null;
    duration_seconds: number | null;
    available_caption_languages: Array<{ code: string; type: string }>;
  } | null>(null);

  // Upload state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState('');
  const [uploadLang, setUploadLang] = useState('');
  const [uploadProgress, setUploadProgress] = useState(0);
  const [dragging, setDragging] = useState(false);

  // Active processing lecture
  const [submitting, setSubmitting] = useState(false);
  const [activeLecture, setActiveLecture] = useState<Lecture | null>(null);
  const [manualText, setManualText] = useState('');
  const [savingManual, setSavingManual] = useState(false);

  useEffect(() => {
    if (!activeLecture) return;
    if (activeLecture.status === 'ready' || activeLecture.status === 'failed' || activeLecture.status === 'needs_transcript') {
      return;
    }
    const timer = setInterval(async () => {
      try {
        const updated = await api.getLecture(activeLecture.id);
        setActiveLecture(updated);
        if (updated.status === 'ready') {
          showToast('Transcript ready! Opening lecture workspace...', 'success');
        }
      } catch {
        // Ignore poll blip
      }
    }, 2000);
    return () => clearInterval(timer);
  }, [activeLecture, showToast]);

  const handlePreviewYouTube = async () => {
    if (!ytUrl.trim()) return;
    setPreviewing(true);
    setPreview(null);
    try {
      const meta = await api.previewYouTube(ytUrl.trim());
      setPreview(meta);
      if (meta.available_caption_languages.length > 0) {
        setYtLang(meta.available_caption_languages[0].code);
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Unable to preview YouTube URL', 'error');
    } finally {
      setPreviewing(false);
    }
  };

  const handleYouTubeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ytUrl.trim()) return;
    setSubmitting(true);
    try {
      const lec = await api.ingestYouTube(ytUrl.trim(), ytLang || undefined);
      setActiveLecture(lec);
      showToast('Lecture added! Extracting captions or audio transcript...', 'info');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'YouTube ingestion failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const validateAndPickFile = (file: File) => {
    const ext = '.' + (file.name.split('.').pop() || '').toLowerCase();
    if (!ALLOWED_EXTS.includes(ext)) {
      showToast(`Unsupported format '${ext}'. Allowed: ${ALLOWED_EXTS.join(', ')}`, 'error');
      return;
    }
    if (file.size > 500 * 1024 * 1024) {
      showToast('File exceeds maximum 500 MB limit.', 'error');
      return;
    }
    setSelectedFile(file);
    if (!uploadTitle) {
      setUploadTitle(file.name.replace(/\.[^/.]+$/, ''));
    }
  };

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return;
    setSubmitting(true);
    setUploadProgress(0);
    try {
      const lec = await api.uploadMedia(selectedFile, uploadTitle, uploadLang, setUploadProgress);
      setActiveLecture(lec);
      showToast('Upload complete! Extracting audio and transcribing...', 'info');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Upload failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleManualSave = async () => {
    if (!activeLecture || manualText.trim().length < 20) {
      showToast('Please enter at least 20 characters of lecture transcript.', 'error');
      return;
    }
    setSavingManual(true);
    try {
      await api.saveManualTranscript(activeLecture.id, manualText, 'en');
      const updated = await api.getLecture(activeLecture.id);
      setActiveLecture(updated);
      showToast('Manual transcript saved!', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save transcript', 'error');
    } finally {
      setSavingManual(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">New Lecture</h1>
        <p className="text-sm text-slate-500 dark:text-zinc-400 mt-1">
          Import a YouTube lecture or upload a local video/audio recording to extract transcripts, summaries, and quizzes.
        </p>
      </div>

      {/* Mode Tabs */}
      <div className="inline-flex p-1 rounded-xl bg-slate-200/70 dark:bg-zinc-800">
        <button
          type="button"
          onClick={() => setTab('youtube')}
          className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
            tab === 'youtube'
              ? 'bg-white dark:bg-zinc-900 text-slate-900 dark:text-white shadow-xs'
              : 'text-slate-600 dark:text-zinc-400'
          }`}
        >
          <Youtube className="h-4 w-4 text-rose-500" />
          YouTube Lecture URL
        </button>
        <button
          type="button"
          onClick={() => setTab('upload')}
          className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
            tab === 'upload'
              ? 'bg-white dark:bg-zinc-900 text-slate-900 dark:text-white shadow-xs'
              : 'text-slate-600 dark:text-zinc-400'
          }`}
        >
          <UploadCloud className="h-4 w-4 text-indigo-500" />
          Upload Video / Audio
        </button>
      </div>

      {tab === 'youtube' ? (
        <form
          onSubmit={handleYouTubeSubmit}
          className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6 space-y-5"
        >
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-zinc-300 mb-1.5">
              Paste your YouTube lecture URL
            </label>
            <div className="flex flex-col sm:flex-row gap-2">
              <div className="relative flex-1">
                <Link2 className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="url"
                  required
                  value={ytUrl}
                  onChange={(e) => setYtUrl(e.target.value)}
                  placeholder="https://www.youtube.com/watch?v=..."
                  className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
                />
              </div>
              <button
                type="button"
                onClick={handlePreviewYouTube}
                disabled={previewing || !ytUrl.trim()}
                className="px-4 py-2.5 rounded-lg border border-slate-200 dark:border-zinc-700 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-zinc-800 cursor-pointer disabled:opacity-50"
              >
                {previewing ? 'Fetching...' : 'Fetch Info'}
              </button>
            </div>
          </div>

          {preview && (
            <div className="rounded-xl border border-slate-200 dark:border-zinc-800 bg-slate-50 dark:bg-zinc-800/60 p-4 flex flex-col sm:flex-row gap-4">
              {preview.thumbnail_url && (
                <img
                  src={preview.thumbnail_url}
                  alt={preview.title}
                  className="w-full sm:w-44 h-28 object-cover rounded-lg shrink-0"
                />
              )}
              <div className="space-y-2 flex-1 min-w-0">
                <div className="text-sm font-semibold">{preview.title}</div>
                <div className="text-xs text-slate-500 dark:text-zinc-400 flex flex-wrap items-center gap-3">
                  {preview.channel_name && <span>Channel: {preview.channel_name}</span>}
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" /> {formatDuration(preview.duration_seconds)}
                  </span>
                </div>
                {preview.available_caption_languages.length > 0 ? (
                  <div className="pt-1">
                    <label className="text-[11px] font-medium text-slate-600 dark:text-zinc-300 mr-2">
                      Caption Language:
                    </label>
                    <select
                      value={ytLang}
                      onChange={(e) => setYtLang(e.target.value)}
                      className="px-2.5 py-1 text-xs rounded-md border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-900"
                    >
                      {preview.available_caption_languages.map((c) => (
                        <option key={c.code} value={c.code}>
                          {c.code} ({c.type})
                        </option>
                      ))}
                    </select>
                  </div>
                ) : (
                  <div className="text-xs text-amber-700 dark:text-amber-300">
                    No YouTube subtitles detected — free AI audio transcription (Groq Whisper, Gemini Audio, or Cloudflare Whisper) or manual transcript will be used.
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              {submitting ? 'Starting Ingestion...' : 'Process YouTube Lecture'}
            </button>
          </div>
        </form>
      ) : (
        <form
          onSubmit={handleUploadSubmit}
          className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6 space-y-5"
        >
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              const f = e.dataTransfer.files?.[0];
              if (f) validateAndPickFile(f);
            }}
            className={`border-2 border-dashed rounded-xl p-8 text-center transition-colors ${
              dragging
                ? 'border-indigo-500 bg-indigo-50/50 dark:bg-indigo-950/30'
                : 'border-slate-300 dark:border-zinc-700'
            }`}
          >
            <FileAudio className="h-10 w-10 text-indigo-500 mx-auto mb-3" />
            <div className="text-sm font-medium">
              {selectedFile ? selectedFile.name : 'Drag & drop a lecture video or audio file'}
            </div>
            <p className="text-xs text-slate-500 dark:text-zinc-400 mt-1">
              Supports MP4, MOV, WEBM, MP3, WAV, M4A (max 500 MB)
            </p>
            <label className="mt-4 inline-block px-4 py-2 rounded-lg border border-slate-200 dark:border-zinc-700 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-zinc-800 cursor-pointer">
              Browse Files
              <input
                type="file"
                accept={ALLOWED_EXTS.join(',')}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) validateAndPickFile(f);
                }}
                className="hidden"
              />
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1.5">Lecture Title</label>
              <input
                type="text"
                value={uploadTitle}
                onChange={(e) => setUploadTitle(e.target.value)}
                placeholder="e.g., CS229 Lecture 4 — Neural Networks"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1.5">Audio Language (Optional)</label>
              <input
                type="text"
                value={uploadLang}
                onChange={(e) => setUploadLang(e.target.value)}
                placeholder="e.g., en"
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-800"
              />
            </div>
          </div>

          {submitting && (
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs text-slate-500">
                <span>Uploading media...</span>
                <span>{uploadProgress}%</span>
              </div>
              <div className="h-2 rounded-full bg-slate-100 dark:bg-zinc-800 overflow-hidden">
                <div
                  className="h-full bg-indigo-600 transition-all"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={submitting || !selectedFile}
              className="px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              {submitting ? 'Uploading...' : 'Upload & Process Lecture'}
            </button>
          </div>
        </form>
      )}

      {/* Processing Progress Card */}
      {activeLecture && (
        <div className="rounded-2xl border border-slate-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-6 space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-sm font-semibold">{activeLecture.title}</div>
              <div className="text-xs text-slate-500 dark:text-zinc-400 mt-0.5">
                {activeLecture.status_message || 'Processing...'}
              </div>
            </div>
            <StatusBadge status={activeLecture.status} />
          </div>

          <div className="h-2 rounded-full bg-slate-100 dark:bg-zinc-800 overflow-hidden">
            <div
              className={`h-full transition-all ${
                activeLecture.status === 'ready'
                  ? 'bg-emerald-500'
                  : activeLecture.status === 'needs_transcript'
                  ? 'bg-amber-500'
                  : 'bg-indigo-600'
              }`}
              style={{ width: `${activeLecture.progress_percent}%` }}
            />
          </div>

          {(activeLecture.status === 'processing' || activeLecture.status === 'transcribing') && (
            <div className="flex items-center gap-2 text-xs text-indigo-600 dark:text-indigo-400">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Working in background... you can stay here or browse other lectures.</span>
            </div>
          )}

          {activeLecture.status === 'ready' && (
            <div className="flex items-center justify-between pt-2">
              <div className="flex items-center gap-2 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                <CheckCircle2 className="h-4 w-4" />
                Transcript ready for AI summarization &amp; quiz generation!
              </div>
              <button
                onClick={() => navigate(`/lectures/${activeLecture.id}`)}
                className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer"
              >
                Open Lecture Workspace
              </button>
            </div>
          )}

          {activeLecture.status === 'needs_transcript' && (
            <div className="rounded-xl border border-amber-200 dark:border-amber-900 bg-amber-50/70 dark:bg-amber-950/30 p-4 space-y-3">
              <div className="flex items-start gap-2 text-xs text-amber-900 dark:text-amber-200">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                <div>
                  <div className="font-semibold">Audio transcription required</div>
                  <p className="mt-0.5">{activeLecture.status_message}</p>
                </div>
              </div>
              <textarea
                rows={5}
                value={manualText}
                onChange={(e) => setManualText(e.target.value)}
                placeholder="Paste your lecture transcript here (optional [MM:SS] timestamps supported)..."
                className="w-full p-3 text-xs rounded-lg border border-amber-200 dark:border-zinc-700 bg-white dark:bg-zinc-900"
              />
              <div className="flex flex-wrap gap-2 justify-end">
                <button
                  type="button"
                  onClick={() => navigate('/settings')}
                  className="px-3.5 py-1.5 rounded-lg border border-slate-200 dark:border-zinc-700 bg-white dark:bg-zinc-900 text-xs font-semibold cursor-pointer"
                >
                  Configure Free STT in Settings
                </button>
                <button
                  type="button"
                  onClick={handleManualSave}
                  disabled={savingManual}
                  className="px-4 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold cursor-pointer"
                >
                  {savingManual ? 'Saving...' : 'Save Manual Transcript'}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
