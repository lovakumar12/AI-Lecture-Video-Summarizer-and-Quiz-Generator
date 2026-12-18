import type {
  AnalyticsOverview,
  Lecture,
  ProviderModel,
  ProvidersListResponse,
  ProviderStatus,
  Quiz,
  QuizAttempt,
  StudyMaterial,
  Summary,
  Transcript,
  User,
} from '../types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

let inMemoryToken: string | null = null;

export function setInMemoryToken(token: string | null) {
  inMemoryToken = token;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (inMemoryToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${inMemoryToken}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errJson = await res.json();
      detail = errJson.detail || errJson.message || detail;
    } catch {
      const txt = await res.text();
      if (txt) detail = txt.slice(0, 200);
    }
    throw new Error(detail);
  }

  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export async function downloadFile(path: string, fallbackFilename: string): Promise<void> {
  const headers = new Headers();
  if (inMemoryToken) {
    headers.set('Authorization', `Bearer ${inMemoryToken}`);
  }
  const res = await fetch(`${API_BASE}${path}`, {
    headers,
    credentials: 'include',
  });
  if (!res.ok) {
    throw new Error(`Export failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fallbackFilename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const api = {
  // Auth
  register: (payload: { email: string; full_name: string; password: string; role?: string }) =>
    request<{ access_token: string; user: User }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    request<{ access_token: string; user: User }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  logout: () => request<{ status: string }>('/api/auth/logout', { method: 'POST' }),
  me: () => request<User>('/api/auth/me'),

  // Settings & Providers
  getProviders: () => request<ProvidersListResponse>('/api/settings/providers'),
  saveProvider: (payload: {
    provider_name: string;
    enabled: boolean;
    api_key?: string;
    account_id?: string;
    selected_model?: string;
    manual_model_id?: string;
    allow_unverified_models?: boolean;
  }) =>
    request<ProviderStatus>('/api/settings/providers', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteProviderCredentials: (providerName: string) =>
    request<ProviderStatus>(`/api/settings/providers/${providerName}`, { method: 'DELETE' }),
  testProvider: (providerName: string) =>
    request<{
      connected: boolean;
      status: string;
      message: string;
      models: ProviderModel[];
      free_tier_info: Record<string, unknown>;
      provider: ProviderStatus;
    }>(`/api/settings/providers/${providerName}/test`, { method: 'POST' }),
  getProviderModels: (providerName: string) =>
    request<{ provider: string; models: ProviderModel[] }>(`/api/settings/providers/${providerName}/models`),
  updateRouting: (payload: {
    routing_mode: 'automatic' | 'manual' | 'fallback';
    primary_provider: string | null;
    free_only_mode: boolean;
  }) =>
    request<{ routing_mode: string; primary_provider: string | null; free_only_mode: boolean }>(
      '/api/settings/routing',
      { method: 'PUT', body: JSON.stringify(payload) }
    ),

  // Videos & Lectures
  previewYouTube: (url: string) =>
    request<{
      video_id: string;
      title: string;
      channel_name: string | null;
      thumbnail_url: string | null;
      duration_seconds: number | null;
      available_caption_languages: Array<{ code: string; type: string }>;
    }>('/api/videos/youtube/preview', { method: 'POST', body: JSON.stringify({ url }) }),
  ingestYouTube: (url: string, language?: string) =>
    request<Lecture>('/api/videos/youtube', {
      method: 'POST',
      body: JSON.stringify({ url, language: language || null }),
    }),
  uploadMedia: (
    file: File,
    title: string,
    language: string,
    onProgress: (pct: number) => void
  ): Promise<Lecture> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${API_BASE}/api/videos/upload`);
      xhr.withCredentials = true;
      if (inMemoryToken) {
        xhr.setRequestHeader('Authorization', `Bearer ${inMemoryToken}`);
      }
      xhr.upload.onprogress = (evt) => {
        if (evt.lengthComputable) {
          onProgress(Math.round((evt.loaded / evt.total) * 100));
        }
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText) as Lecture);
        } else {
          try {
            const err = JSON.parse(xhr.responseText);
            reject(new Error(err.detail || `Upload failed (${xhr.status})`));
          } catch {
            reject(new Error(`Upload failed (${xhr.status})`));
          }
        }
      };
      xhr.onerror = () => reject(new Error('Network error during media upload.'));
      const fd = new FormData();
      fd.append('file', file);
      if (title.trim()) fd.append('title', title.trim());
      if (language.trim()) fd.append('language', language.trim());
      xhr.send(fd);
    }),
  listLectures: (search?: string) =>
    request<Lecture[]>(`/api/videos${search ? `?search=${encodeURIComponent(search)}` : ''}`),
  getLecture: (id: number) => request<Lecture>(`/api/videos/${id}`),
  deleteLecture: (id: number) => request<{ status: string }>(`/api/videos/${id}`, { method: 'DELETE' }),

  // Transcripts
  getTranscript: (lectureId: number) => request<Transcript>(`/api/transcription/${lectureId}`),
  triggerTranscription: (lectureId: number, language?: string) =>
    request<Transcript>(`/api/transcription/${lectureId}`, {
      method: 'POST',
      body: JSON.stringify({ language: language || null }),
    }),
  saveManualTranscript: (lectureId: number, text: string, language = 'en') =>
    request<Transcript>(`/api/transcription/${lectureId}/manual`, {
      method: 'POST',
      body: JSON.stringify({ text, language }),
    }),

  // Summaries
  generateSummary: (payload: {
    lecture_id: number;
    summary_type: string;
    provider_override?: string;
    model_override?: string;
  }) =>
    request<Summary>('/api/summaries/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listSummaries: (lectureId?: number) =>
    request<Summary[]>(`/api/summaries${lectureId ? `?lecture_id=${lectureId}` : ''}`),
  getSummary: (id: number) => request<Summary>(`/api/summaries/${id}`),
  deleteSummary: (id: number) => request<{ status: string }>(`/api/summaries/${id}`, { method: 'DELETE' }),

  // Quizzes
  generateQuiz: (payload: {
    lecture_id: number;
    num_questions: number;
    difficulty: string;
    question_type: string;
    topics?: string[];
    language?: string;
    show_explanations?: boolean;
    provider_override?: string;
    model_override?: string;
  }) =>
    request<Quiz>('/api/quizzes/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listQuizzes: (lectureId?: number) =>
    request<Quiz[]>(`/api/quizzes${lectureId ? `?lecture_id=${lectureId}` : ''}`),
  getQuiz: (id: number, includeAnswers = false) =>
    request<Quiz>(`/api/quizzes/${id}?include_answers=${includeAnswers}`),
  submitQuiz: (
    quizId: number,
    answers: Array<{ question_id: number; user_answer: string | null }>,
    timeTakenSeconds?: number
  ) =>
    request<QuizAttempt>(`/api/quizzes/${quizId}/submit`, {
      method: 'POST',
      body: JSON.stringify({ answers, time_taken_seconds: timeTakenSeconds }),
    }),
  getQuizResults: (quizId: number) =>
    request<{ quiz: Quiz; attempts: QuizAttempt[] }>(`/api/quizzes/${quizId}/results`),
  deleteQuiz: (id: number) => request<{ status: string }>(`/api/quizzes/${id}`, { method: 'DELETE' }),

  // Study Materials
  generateStudyMaterial: (payload: {
    lecture_id: number;
    material_type: string;
    provider_override?: string;
    model_override?: string;
  }) =>
    request<StudyMaterial>('/api/study-materials/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listStudyMaterials: (lectureId?: number) =>
    request<StudyMaterial[]>(`/api/study-materials${lectureId ? `?lecture_id=${lectureId}` : ''}`),
  deleteStudyMaterial: (id: number) =>
    request<{ status: string }>(`/api/study-materials/${id}`, { method: 'DELETE' }),

  // Analytics
  getAnalyticsOverview: () => request<AnalyticsOverview>('/api/analytics/overview'),
};
