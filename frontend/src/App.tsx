import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ThemeProvider } from './context/ThemeContext';
import { ToastProvider } from './context/ToastContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AppLayout } from './layouts/AppLayout';
import { AuthPage } from './pages/AuthPage';
import { DashboardPage } from './pages/DashboardPage';
import { NewLecturePage } from './pages/NewLecturePage';
import { MyLecturesPage } from './pages/MyLecturesPage';
import { LectureDetailPage } from './pages/LectureDetailPage';
import { SummariesPage } from './pages/SummariesPage';
import { QuizGeneratorPage } from './pages/QuizGeneratorPage';
import { MyQuizzesPage } from './pages/MyQuizzesPage';
import { QuizPlayerPage } from './pages/QuizPlayerPage';
import { StudyMaterialsPage } from './pages/StudyMaterialsPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { SettingsPage } from './pages/SettingsPage';

const AppRoutes: React.FC = () => {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-zinc-950 text-sm text-slate-500">
        Loading AI Lecture Intelligence...
      </div>
    );
  }

  if (!user) {
    return <AuthPage />;
  }

  return (
    <Routes>
      <Route path="/" element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="new-lecture" element={<NewLecturePage />} />
        <Route path="lectures" element={<MyLecturesPage />} />
        <Route path="lectures/:id" element={<LectureDetailPage />} />
        <Route path="summaries" element={<SummariesPage />} />
        <Route path="quiz-generator" element={<QuizGeneratorPage />} />
        <Route path="quizzes" element={<MyQuizzesPage />} />
        <Route path="quizzes/:id" element={<QuizPlayerPage />} />
        <Route path="study-materials" element={<StudyMaterialsPage />} />
        <Route path="analytics" element={<AnalyticsPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
};

export function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

export default App;
