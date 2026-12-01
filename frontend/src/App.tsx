import { Navigate, Route, Routes } from 'react-router-dom';
import ProtectedShell from './components/ProtectedShell';
import AlertDetails from './pages/AlertDetails';
import Alerts from './pages/Alerts';
import DetectionRules from './pages/DetectionRules';
import EventExplorer from './pages/EventExplorer';
import LiveMonitoring from './pages/LiveMonitoring';
import Login from './pages/Login';
import Overview from './pages/Overview';
import Register from './pages/Register';
import Settings from './pages/Settings';
import Sources from './pages/Sources';

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />

      <Route element={<ProtectedShell />}>
        <Route path="/" element={<Overview />} />
        <Route path="/monitoring" element={<LiveMonitoring />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/alerts/:id" element={<AlertDetails />} />
        <Route path="/events" element={<EventExplorer />} />
        <Route path="/sources" element={<Sources />} />
        <Route path="/rules" element={<DetectionRules />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}