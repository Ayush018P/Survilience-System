import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Bot, Camera, RefreshCw, ShieldAlert } from 'lucide-react';
import apiClient from '../api/client';
import { useSurveillance } from '../context/SurveillanceContext';
import './SocPages.css';

const SecurityOverviewPage = () => {
  const { isStreaming } = useSurveillance();
  const [analytics, setAnalytics] = useState(null);
  const [cameras, setCameras] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadOverview = async () => {
    try {
      setError(null);
      const [aRes, cRes, iRes, apRes, evRes] = await Promise.all([
        apiClient.get('/analytics'),
        apiClient.get('/cameras'),
        apiClient.get('/incidents?limit=15'),
        apiClient.get('/approvals?status=pending'),
        apiClient.get('/events?limit=25'),
      ]);
      setAnalytics(aRes.data);
      setCameras(cRes.data || []);
      setIncidents(iRes.data || []);
      setApprovals(apRes.data || []);
      setEvents((evRes.data?.events || []).filter((ev) => ev.person_name !== 'Low Quality'));
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load operational overview');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOverview();
  }, []);

  const openIncidents = incidents.filter((i) => ['open', 'investigating', 'escalated'].includes(i.status));
  const resolvedIncidents = incidents.filter((i) => ['resolved', 'dismissed'].includes(i.status));
  const activeCams = cameras.filter((c) => c.is_active !== 0).length;

  if (loading) {
    return <div className="soc-empty">Loading Security Operations overview...</div>;
  }

  return (
    <div className="soc-page">
      <div className="soc-header">
        <div>
          <h2>Security Overview</h2>
          <div className="soc-subtitle">Live facility posture, policy incident queue, and edge inference telemetry</div>
        </div>
        <button className="soc-btn" onClick={loadOverview}>
          <RefreshCw size={13} /> Refresh
        </button>
      </div>

      {error && <div className="soc-banner">{error}</div>}

      <div className="soc-kpi-grid">
        {[
          {
            label: 'Cameras Online',
            value: `${activeCams} / ${cameras.length}`,
            meta: isStreaming ? 'Live feed active' : 'No active stream',
            icon: Camera,
            color: '#38bdf8',
          },
          {
            label: 'Open Incidents',
            value: openIncidents.length,
            meta: `${resolvedIncidents.length} resolved / dismissed`,
            icon: ShieldAlert,
            color: openIncidents.length > 0 ? '#f59e0b' : '#10b981',
          },
          {
            label: 'Pending Approvals',
            value: approvals.length,
            meta: <Link to="/ai-ops">Review in AI Operations</Link>,
            icon: Bot,
            color: approvals.length > 0 ? '#f59e0b' : '#a1a1aa',
          },
        ].map((kpi, idx) => {
          const Icon = kpi.icon;
          return (
            <motion.div
              key={kpi.label}
              className="soc-kpi"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2, delay: idx * 0.04 }}
            >
              <div className="soc-kpi-top">
                <span className="soc-kpi-label">{kpi.label}</span>
                <Icon size={15} color={kpi.color} />
              </div>
              <div className="soc-kpi-value">{kpi.value}</div>
              <div className="soc-kpi-meta">{kpi.meta}</div>
            </motion.div>
          );
        })}
      </div>

      <div className="soc-grid-2">
        <div className="soc-panel">
          <div className="soc-panel-header">
            <h3 className="soc-panel-title">Policy Incident Queue</h3>
            <Link to="/incidents" className="soc-btn">Incident Center</Link>
          </div>
          {incidents.length === 0 ? (
            <div className="soc-empty">No policy incidents recorded.</div>
          ) : (
            <div className="soc-table-wrap">
              <table className="soc-table">
                <thead>
                  <tr><th>ID</th><th>Title</th><th>Severity</th><th>Status</th><th>Events</th></tr>
                </thead>
                <tbody>
                  {incidents.slice(0, 6).map((inc) => (
                    <tr key={inc.id}>
                      <td className="mono">#{inc.id}</td>
                      <td>{inc.title}</td>
                      <td><span className={`soc-badge ${inc.severity}`}>{inc.severity}</span></td>
                      <td><span className={`soc-badge ${inc.status}`}>{inc.status}</span></td>
                      <td className="mono">{inc.event_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="soc-panel">
          <div className="soc-panel-header">
            <h3 className="soc-panel-title">Recent Recognition Events</h3>
            <span className="soc-subtitle">Subjects: {analytics?.total_subjects ?? '—'}</span>
          </div>
          {events.length === 0 ? (
            <div className="soc-empty">No recognition events recorded yet.</div>
          ) : (
            <div className="soc-table-wrap">
              <table className="soc-table">
                <thead>
                  <tr><th>ID</th><th>Outcome</th><th>Subject</th><th>Conf</th><th>Latency</th></tr>
                </thead>
                <tbody>
                  {events.slice(0, 6).map((ev) => (
                    <tr key={ev.id}>
                      <td className="mono">#{ev.id}</td>
                      <td><span className={`soc-badge ${ev.event_type === 'recognized' ? 'recognized' : 'unidentified'}`}>{ev.event_type}</span></td>
                      <td>{ev.person_name || 'Unidentified'}</td>
                      <td className="mono">{(ev.confidence * 100).toFixed(1)}%</td>
                      <td className="mono">{ev.hybrid_latency_ms ? `${ev.hybrid_latency_ms.toFixed(1)} ms` : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default SecurityOverviewPage;
