import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppStateProvider } from './context/AppStateContext';
import { AppLayout } from './components/layout/AppLayout';
import { HomePage } from './pages/HomePage';
import { UploadComplaintsPage } from './pages/UploadComplaintsPage';
import { ReviewFindingsPage } from './pages/ReviewFindingsPage';
import { ReportsPage } from './pages/ReportsPage';
import { ComplaintInvestigationPage } from './pages/ComplaintInvestigationPage';

export function App() {
  return (
    <AppStateProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/upload" element={<UploadComplaintsPage />} />
            <Route path="/review" element={<ReviewFindingsPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route
              path="/complaints/:id"
              element={<ComplaintInvestigationPage />}
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppStateProvider>
  );
}

export default App;
