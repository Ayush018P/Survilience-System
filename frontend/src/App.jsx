import { Routes, Route, Navigate } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import { AuthProvider, useAuth } from './context/AuthContext';
import { SurveillanceProvider } from './context/SurveillanceContext';
import Layout from './components/Layout/Layout';
import LoginPage from './pages/LoginPage';
import SecurityOverviewPage from './pages/SecurityOverviewPage';
import LiveMonitoringPage from './pages/LiveMonitoringPage';
import IncidentCenterPage from './pages/IncidentCenterPage';
import AIOperationsPage from './pages/AIOperationsPage';
import AccessZonePage from './pages/AccessZonePage';
import ModelLabPage from './pages/ModelLabPage';
import SystemSettingsPage from './pages/SystemSettingsPage';

function ProtectedRoute({ children }) {
  const { isAuthenticated, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex-center" style={{ height: '100vh', color: 'var(--text-secondary)' }}>
        Authenticating session...
      </div>
    );
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/overview" replace />} />
        <Route path="overview" element={<SecurityOverviewPage />} />
        <Route path="monitoring" element={<LiveMonitoringPage />} />
        <Route path="incidents" element={<IncidentCenterPage />} />
        <Route path="ai-ops" element={<AIOperationsPage />} />
        <Route path="access" element={<AccessZonePage />} />
        <Route path="models" element={<ModelLabPage />} />
        <Route path="settings" element={<SystemSettingsPage />} />

        {/* Legacy route redirects */}
        <Route path="dashboard" element={<Navigate to="/overview" replace />} />
        <Route path="surveillance" element={<Navigate to="/monitoring" replace />} />
        <Route path="alerts" element={<Navigate to="/incidents" replace />} />
        <Route path="users" element={<Navigate to="/access" replace />} />
        <Route path="users/register" element={<Navigate to="/access" replace />} />
        <Route path="cameras" element={<Navigate to="/access" replace />} />
        <Route path="assistant" element={<Navigate to="/ai-ops" replace />} />
      </Route>
      <Route path="*" element={<Navigate to="/overview" replace />} />
    </Routes>
  );
}

function App() {
  return (
    <AuthProvider>
      <Toaster
        position="top-right"
        toastOptions={{
          style: {
            background: 'var(--bg-card)',
            color: 'var(--text-primary)',
            border: '1px solid var(--glass-border)',
          },
        }}
      />
      <SurveillanceProvider>
        <AppRoutes />
      </SurveillanceProvider>
    </AuthProvider>
  );
}

export default App;
