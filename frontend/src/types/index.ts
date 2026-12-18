export interface User {
  id: number;
  email: string;
  full_name: string;
  role: string;
  routing_mode: 'automatic' | 'manual' | 'fallback';
  primary_provider: string | null;
  free_only_mode: boolean;
}

export interface ProviderModel {
  id: string;
  name: string;
  context_length: number | null;
  is_free_verified: boolean;
  pricing_tier: 'free' | 'free_tier' | 'unverified' | 'paid';
  description: string;
  supports_json_mode: boolean;
}

export interface ProviderStatus {
  provider_name: string;
  display_name: string;
  website_url: string;
  requires_account_id: boolean;
  enabled: boolean;
  has_api_key: boolean;
  masked_api_key: string | null;
  account_id: string | null;
  selected_model: string | null;
  manual_model_id: string | null;
  allow_unverified_models: boolean;
  status: string;
  last_error: string | null;
  free_tier_info: Record<string, unknown>;
  last_tested_at: string | null;
  last_connected_at: string | null;
  default_models: ProviderModel[];
}

export interface ProvidersListResponse {
  routing_mode: 'automatic' | 'manual' | 'fallback';
  primary_provider: string | null;
  free_only_mode: boolean;
  providers: ProviderStatus[];
}

export interface Lecture {
  id: number;
  title: string;
  source_type: 'youtube' | 'upload';
  source_url: string | null;
  youtube_video_id: string | null;
  channel_name: string | null;
  thumbnail_url: string | null;
  duration_seconds: number | null;
  status: string;
  progress_percent: number;
  status_message: string | null;
  error_message: string | null;
  available_caption_languages: Array<{ code: string; type: string }>;
  has_transcript: boolean;
  summaries_count: number;
  quizzes_count: number;
  study_materials_count: number;
  created_at: string;
  updated_at: string;
}

export interface TranscriptSegment {
  start: number;
  end: number;
  timestamp: string;
  text: string;
}

export interface Transcript {
  id: number;
  lecture_id: number;
  language: string;
  source: string;
  full_text: string;
  segments: TranscriptSegment[];
  word_count: number;
  created_at: string;
}

export interface SummaryContent {
  lecture_title: string;
  introduction: string;
  main_topics: Array<{
    title: string;
    timestamp_range?: string;
    summary: string;
    subtopics?: string[];
  }>;
  subtopics: string[];
  important_definitions: Array<{ term: string; definition: string }>;
  key_concepts: Array<{ concept: string; explanation: string }>;
  important_explanations: Array<{ topic?: string; explanation?: string } | string>;
  examples_mentioned: Array<{ example: string; context: string }>;
  important_formulas: Array<{ name: string; formula: string; meaning: string }>;
  key_takeaways: string[];
  final_conclusion: string;
}

export interface Summary {
  id: number;
  lecture_id: number;
  lecture_title: string;
  summary_type: string;
  summary_type_label: string;
  title: string;
  content: SummaryContent;
  provider_used: string;
  model_used: string;
  created_at: string;
}

export interface Question {
  id: number;
  question_type: 'mcq' | 'true_false' | 'fill_in_blank' | 'short_answer' | 'conceptual';
  question_text: string;
  options: string[] | null;
  correct_answer?: string;
  explanation?: string;
  difficulty: 'easy' | 'medium' | 'hard';
  topic: string;
  timestamp_ref: string | null;
  order_index: number;
}

export interface Quiz {
  id: number;
  lecture_id: number;
  lecture_title: string;
  title: string;
  difficulty: string;
  question_type: string;
  language: string;
  num_questions: number;
  show_explanations: boolean;
  provider_used: string;
  model_used: string;
  attempts_count: number;
  latest_score: number | null;
  created_at: string;
  questions?: Question[];
}

export interface QuizAttempt {
  attempt_id: number;
  quiz_id: number;
  quiz_title: string;
  total_questions: number;
  correct_count: number;
  incorrect_count: number;
  unanswered_count: number;
  score_percent: number;
  time_taken_seconds: number | null;
  topic_breakdown: Array<{ topic: string; total: number; correct: number; accuracy_percent: number }>;
  difficulty_breakdown: Array<{ difficulty: string; total: number; correct: number; accuracy_percent: number }>;
  weak_areas: string[];
  question_review: Array<{
    question_id: number;
    question_type: string;
    question_text: string;
    options: string[] | null;
    difficulty: string;
    topic: string;
    timestamp_ref: string | null;
    user_answer: string | null;
    correct_answer: string;
    is_correct: boolean;
    explanation: string;
  }>;
  created_at: string;
}

export interface StudyMaterial {
  id: number;
  lecture_id: number;
  lecture_title: string;
  material_type: string;
  material_type_label: string;
  title: string;
  content: Record<string, unknown>;
  provider_used: string;
  model_used: string;
  created_at: string;
}

export interface AnalyticsOverview {
  totals: {
    lectures: number;
    summaries: number;
    quizzes: number;
    questions: number;
    study_materials: number;
    average_quiz_score: number | null;
  };
  recent_activity: Array<{
    kind: string;
    id: number;
    title: string;
    status: string;
    timestamp: string;
  }>;
  provider_usage: Array<{
    provider_name: string;
    model_name: string;
    requests_made: number;
    successful_requests: number;
    failed_requests: number;
    fallback_requests: number;
    tokens_consumed: number | null;
  }>;
  fallback_events: Array<{
    id: number;
    from_provider: string | null;
    to_provider: string;
    model_name: string;
    operation: string;
    success: boolean;
    timestamp: string;
  }>;
  provider_health: Array<{
    provider_name: string;
    display_name: string;
    enabled: boolean;
    status: string;
    selected_model: string | null;
    free_tier_info: Record<string, unknown>;
  }>;
  routing_mode: string;
  free_only_mode: boolean;
}
