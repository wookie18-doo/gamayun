import { useAtomValue } from 'jotai';
import type { ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { BookReviewPage } from '@/pages/book-review';
import { BooksPage } from '@/pages/books';
import { ExerciseGeneratePage } from '@/pages/exercise-generate';
import { FamilyPage } from '@/pages/family';
import { ForgotPasswordPage } from '@/pages/forgot-password';
import { LoginPage } from '@/pages/login';
import { NotFoundPage } from '@/pages/not-found';
import { PlanPage } from '@/pages/plan';
import { ProgressPage } from '@/pages/progress';
import { RegisterPage } from '@/pages/register';
import { ReviewPage } from '@/pages/review';
import { WeekPage } from '@/pages/week';
import { sessionAtom } from '@/shared/model';
import { AppShell } from '@/widgets/app-shell';

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route
        element={
          <ProtectedRoute>
            <AppShell />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<Navigate to="/week" replace />} />
        <Route path="/week" element={<WeekPage />} />
        <Route path="/review" element={<ReviewPage />} />
        <Route path="/plan" element={<PlanPage />} />
        <Route path="/books" element={<BooksPage />} />
        <Route path="/books/:bookId" element={<BooksPage />} />
        <Route path="/books/:bookId/review" element={<BookReviewPage />} />
        <Route path="/generate" element={<ExerciseGeneratePage />} />
        <Route path="/progress" element={<ProgressPage />} />
        <Route path="/family" element={<FamilyPage />} />
      </Route>
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}

export function ProtectedRoute(props: ProtectedRouteProps) {
  const session = useAtomValue(sessionAtom);
  const location = useLocation();
  if (session !== 'authenticated') {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  return <>{props.children}</>;
}

export interface ProtectedRouteProps {
  children: ReactNode;
}
