import { lazy, Suspense, type ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './lib/auth';
import { ThemeProvider } from './lib/theme';
import { AlertsProvider } from './lib/alerts';
import { ToastProvider } from './components/ui/toast';
import { ConfirmProvider } from './components/ui/confirm';
import { AppShell } from './components/layout/AppShell';
import { Spinner } from './components/ui';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import type { Role } from './lib/types';

const Live = lazy(() => import('./pages/Live'));
const Events = lazy(() => import('./pages/Events'));
const Analytics = lazy(() => import('./pages/Analytics'));
const Cameras = lazy(() => import('./pages/Cameras'));
const Zones = lazy(() => import('./pages/Zones'));
const Workers = lazy(() => import('./pages/Workers'));
const Supervisors = lazy(() => import('./pages/Supervisors'));
const Users = lazy(() => import('./pages/Users'));
const Settings = lazy(() => import('./pages/Settings'));
const Phone = lazy(() => import('./pages/Phone'));

function Loading() {
  return <div className="grid h-full min-h-[50vh] place-items-center"><Spinner className="h-6 w-6" /></div>;
}

function Protected({ children, roles }: { children: ReactNode; roles?: Role[] }) {
  const { user, loading } = useAuth();
  if (loading) return <Loading />;
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <BrowserRouter>
      <ThemeProvider>
      <ToastProvider>
        <ConfirmProvider>
          <AuthProvider>
            <Suspense fallback={<Loading />}>
              <Routes>
                <Route path="/login" element={<Login />} />
                {/* phone page authenticates with the QR-link token, no login needed */}
                <Route path="/phone/:cameraId" element={<Phone />} />
                <Route element={<Protected><AlertsProvider><AppShell /></AlertsProvider></Protected>}>
                  <Route index element={<Dashboard />} />
                  <Route path="live" element={<Live />} />
                  <Route path="events" element={<Events />} />
                  <Route path="analytics" element={<Analytics />} />
                  <Route path="cameras" element={<Cameras />} />
                  <Route path="zones" element={<Zones />} />
                  <Route path="workers" element={<Workers />} />
                  <Route path="supervisors" element={<Supervisors />} />
                  <Route path="users" element={<Protected roles={['admin']}><Users /></Protected>} />
                  <Route path="settings" element={<Settings />} />
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </Suspense>
          </AuthProvider>
        </ConfirmProvider>
      </ToastProvider>
      </ThemeProvider>
    </BrowserRouter>
  );
}
