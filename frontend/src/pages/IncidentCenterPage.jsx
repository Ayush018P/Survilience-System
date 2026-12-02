import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Download, FileText, RefreshCw, Search } from 'lucide-react';
import toast from 'react-hot-toast';
import apiClient from '../api/client';
import './SocPages.css';

const IncidentCenterPage = () => {
  const [incidents, setIncidents] = useState([]);
  const [selected, setSelected] = useState(null);
  const [statusFilter, setStatusFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [searchTerm, setSearchTerm] = useState('');
  const [loading, setLoading] = useState(true);
  const [reviewNote, setReviewNote] = useState('');

  const loadIncidents = async () => {
    try {
      setLoading(true);
      const params = new URLSearchParams();
      if (statusFilter) params.set('status', statusFilter);
      if (severityFilter) params.set('severity', severityFilter);
      const res = await apiClient.get(`/incidents?${params.toString()}`);
      const rows = res.data || [];
      setIncidents(rows);
      if (rows.length > 0 && (!selected || !rows.some((r) => r.id === selected.id))) {
        setSelected(rows[0]);
      } else if (rows.length === 0) {
        setSelected(null);
      }
    } catch {
      toast.error('Failed to load incidents');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadIncidents();
  }, [statusFilter, severityFilter]);

  const filtered = incidents.filter((inc) =>
    !searchTerm.trim()
      ? true
      : inc.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
        inc.zone_name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        String(inc.id).includes(searchTerm)
  );

  const handleReview = async (incidentId, decision, status) => {
    try {
      const res = await apiClient.post(`/incidents/${incidentId}/review`, {
        decision,
        status,
        note: reviewNote || null,
      });
      toast.success(`Incident #${incidentId} marked ${status}`);
      setSelected(res.data);
      setReviewNote('');
      loadIncidents();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Review failed');
    }
  };

  const handleTriage = async (incidentId) => {
    try {
      await apiClient.post(`/agents/triage/${incidentId}`);
      toast.success(`Triage investigation completed for #${incidentId}`);
      loadIncidents();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Triage failed');
    }
  };

  const handleExportCsv = async () => {
    try {
      const res = await apiClient.get('/events/export?days=30', { responseType: 'blob' });
      const url = URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = 'neuroguard_events_export.csv';
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error('CSV export failed');
    }
  };

  const handleEventPdf = async (eventId) => {
    if (!eventId) return;
    try {
      const res = await apiClient.get(`/events/${eventId}/report`, { responseType: 'blob' });
      const url = URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
      window.open(url, '_blank');
    } catch {
      toast.error('PDF report generation failed');
    }
  };

  const evidenceRefs = selected?.evidence_refs_json ? JSON.parse(selected.evidence_refs_json) : [];

  return (
    <div className="soc-page">
      <div className="soc-header">
        <div>
          <h2>Incident Center</h2>
          <div className="soc-subtitle">Policy-driven incident queue, correlated evidence timeline, and human resolution</div>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          <button className="soc-btn" onClick={handleExportCsv}><Download size={13} /> Export CSV</button>
          <button className="soc-btn" onClick={loadIncidents}><RefreshCw size={13} /> Refresh</button>
        </div>
      </div>

      <div className="soc-panel" style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', alignItems: 'center' }}>
        <div style={{ position: 'relative', flex: '1 1 220px' }}>
          <Search size={14} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
          <input
            className="soc-input"
            style={{ width: '100%', paddingLeft: '2rem' }}
            placeholder="Filter by ID, title, or zone..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>
        <select className="soc-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All Statuses</option>
          <option value="open">Open</option>
          <option value="investigating">Investigating</option>
          <option value="escalated">Escalated</option>
          <option value="resolved">Resolved</option>
          <option value="dismissed">Dismissed</option>
        </select>
        <select className="soc-select" value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
          <option value="">All Severities</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="critical">Critical</option>
        </select>
      </div>

      <div className="soc-grid-2">
        <div className="soc-panel">
          <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Incident Queue ({filtered.length})</h3>
          {loading ? (
            <div className="soc-empty">Loading incidents...</div>
          ) : filtered.length === 0 ? (
            <div className="soc-empty">No incidents match the selected filters.</div>
          ) : (
            <div className="soc-table-wrap">
              <table className="soc-table">
                <thead>
                  <tr><th>ID</th><th>Incident</th><th>Zone</th><th>Severity</th><th>Status</th></tr>
                </thead>
                <tbody>
                  {filtered.map((inc) => (
                    <tr
                      key={inc.id}
                      onClick={() => setSelected(inc)}
                      style={{
                        cursor: 'pointer',
                        background: selected?.id === inc.id ? 'rgba(56, 189, 248, 0.08)' : undefined,
                      }}
                    >
                      <td className="mono">#{inc.id}</td>
                      <td>{inc.title}</td>
                      <td>{inc.zone_name}</td>
                      <td><span className={`soc-badge ${inc.severity}`}>{inc.severity}</span></td>
                      <td><span className={`soc-badge ${inc.status}`}>{inc.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="soc-panel">
          <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Investigation Dossier</h3>
          {!selected ? (
            <div className="soc-empty">Select an incident from the queue to inspect correlated evidence.</div>
          ) : (
            <motion.div
              key={selected.id}
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.16 }}
              style={{ display: 'flex', flexDirection: 'column', gap: '0.8rem', fontSize: '0.84rem' }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--glass-border)', paddingBottom: '0.6rem' }}>
                <div>
                  <span className="mono" style={{ color: 'var(--text-muted)', marginRight: 6 }}>#{selected.id}</span>
                  <strong>{selected.title}</strong>
                </div>
                <span className={`soc-badge ${selected.severity}`}>{selected.severity}</span>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', background: 'var(--bg-primary)', padding: '0.65rem', borderRadius: 6, border: '1px solid var(--glass-border)' }}>
                <div><span style={{ color: 'var(--text-muted)' }}>Policy:</span> <code>{selected.policy_violated || 'none'}</code></div>
                <div><span style={{ color: 'var(--text-muted)' }}>Zone:</span> {selected.zone_name}</div>
                <div><span style={{ color: 'var(--text-muted)' }}>Events:</span> <span className="mono">{selected.event_count}</span></div>
                <div><span style={{ color: 'var(--text-muted)' }}>Review:</span> <span className={`soc-badge ${selected.human_review_status}`}>{selected.human_review_status}</span></div>
              </div>

              <div><strong>Investigation Summary:</strong> <span style={{ color: 'var(--text-secondary)' }}>{selected.summary || 'No summary available.'}</span></div>
              <div><strong>Recommended Action:</strong> <span style={{ color: 'var(--text-secondary)' }}>{selected.recommended_action || '—'}</span></div>

              <div>
                <strong>Evidence References ({evidenceRefs.length}):</strong>
                {evidenceRefs.length === 0 ? (
                  <div style={{ color: 'var(--text-muted)', marginTop: 4 }}>No linked events.</div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4, marginTop: 6 }}>
                    {evidenceRefs.slice(0, 6).map((ref, idx) => (
                      <div key={idx} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0.4rem 0.6rem', background: 'var(--bg-primary)', border: '1px solid var(--glass-border)', borderRadius: 4 }}>
                        <span className="mono" style={{ fontSize: '0.76rem' }}>event:{ref.event_id} · {ref.timestamp || ''}</span>
                        {ref.event_id && (
                          <button className="soc-btn" style={{ padding: '0.2rem 0.5rem', fontSize: '0.74rem' }} onClick={() => handleEventPdf(ref.event_id)}>
                            <FileText size={12} /> PDF
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <input
                className="soc-input"
                placeholder="Operator review note (persisted to immutable AuditLog)..."
                value={reviewNote}
                onChange={(e) => setReviewNote(e.target.value)}
              />

              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                <button className="soc-btn" onClick={() => handleTriage(selected.id)}>Run AI Triage</button>
                <button className="soc-btn primary" onClick={() => handleReview(selected.id, 'approved', 'resolved')}>Resolve</button>
                <button className="soc-btn danger" onClick={() => handleReview(selected.id, 'approved', 'escalated')}>Escalate</button>
                <button className="soc-btn" onClick={() => handleReview(selected.id, 'rejected', 'dismissed')}>Dismiss</button>
              </div>
            </motion.div>
          )}
        </div>
      </div>
    </div>
  );
};

export default IncidentCenterPage;
