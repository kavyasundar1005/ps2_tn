import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppStateProvider } from './context/AppStateContext';
import { AppLayout } from './components/layout/AppLayout';
import { HomePage } from './pages/HomePage';
import { UploadComplaintsPage } from './pages/UploadComplaintsPage';
import { WatchListPage } from './pages/WatchListPage';
import { ReportsPage } from './pages/ReportsPage';
import { ComplaintInvestigationPage } from './pages/ComplaintInvestigationPage';
import { FullCaseReportPage } from './pages/FullCaseReportPage';
import { AdminApprovalsPage } from './pages/AdminApprovalsPage';
import { AdminSettingsPage } from './pages/AdminSettingsPage';

export function App() {
  return (
    <AppStateProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/upload" element={<UploadComplaintsPage />} />
            <Route path="/watch-list" element={<WatchListPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/review" element={<Navigate to="/" replace />} />
            <Route
              path="/complaints/:id"
              element={<ComplaintInvestigationPage />}
            />
            <Route
              path="/complaints/:id/record"
              element={<FullCaseReportPage />}
            />
            <Route path="/admin/approvals" element={<AdminApprovalsPage />} />
            <Route path="/admin/settings" element={<AdminSettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppStateProvider>
  );
}

export default App;
