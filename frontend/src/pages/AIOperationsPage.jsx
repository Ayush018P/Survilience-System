import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Play, Send, Terminal } from 'lucide-react';
import toast from 'react-hot-toast';
import apiClient from '../api/client';
import './SocPages.css';

const AIOperationsPage = () => {
  const [query, setQuery] = useState('');
  const [useLlm, setUseLlm] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [runs, setRuns] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [scanning, setScanning] = useState(false);

  const loadData = async () => {
    try {
      const [rRes, aRes] = await Promise.all([
        apiClient.get('/agents/runs?limit=20'),
        apiClient.get('/approvals'),
      ]);
      setRuns(rRes.data || []);
      setApprovals(aRes.data || []);
    } catch {
      // handled silently on read-only views
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleAnalyze = async (e) => {
    e.preventDefault();
    if (!query.trim()) return;
    setSubmitting(true);
    try {
      const res = await apiClient.post('/agents/analyst/query', { query, use_llm: useLlm });
      setResult(res.data);
      loadData();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Analyst query failed');
    } finally {
      setSubmitting(false);
    }
  };

  const handlePolicyScan = async () => {
    setScanning(true);
    try {
      const res = await apiClient.post('/agents/policy/scan');
      toast.success(res.data.summary);
      loadData();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Policy scan failed');
    } finally {
      setScanning(false);
    }
  };

  const handleApproval = async (id, decision) => {
    try {
      await apiClient.post(`/approvals/${id}/decide`, { decision });
      toast.success(`Approval #${id} ${decision}`);
      loadData();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Decision failed');
    }
  };

  return (
    <div className="soc-page">
      <div className="soc-header">
        <div>
          <h2>AI Operations</h2>
          <div className="soc-subtitle">Tool-calling Security Analyst, autonomous incident triage traces, and human-in-the-loop approval queue</div>
        </div>
        <button className="soc-btn primary" onClick={handlePolicyScan} disabled={scanning}>
          <Play size={13} /> {scanning ? 'Scanning Policies...' : 'Run Policy Alert Scan'}
        </button>
      </div>

      <div className="soc-grid-2">
        <div className="soc-panel">
          <div className="soc-panel-header">
            <h3 className="soc-panel-title"><Terminal size={15} /> Security Analyst Console</h3>
            <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 6 }}>
              <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} />
              Online LLM (Fallback: Deterministic)
            </label>
          </div>

          <form onSubmit={handleAnalyze} style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.9rem' }}>
            <input
              className="soc-input"
              style={{ flex: 1 }}
              placeholder="Investigate events, incidents, cameras, policies, or model benchmarks..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <button type="submit" className="soc-btn primary" disabled={submitting}>
              <Send size={13} /> {submitting ? 'Executing...' : 'Investigate'}
            </button>
          </form>

          {!result ? (
            <div className="soc-empty" style={{ padding: '1.5rem' }}>
              Enter an investigation query to inspect validated tool calls and evidence references.
            </div>
          ) : (
            <motion.div
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', fontSize: '0.83rem' }}
            >
              <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', alignItems: 'center' }}>
                <span className="soc-badge info">{result.mode}</span>
                <span className="soc-badge muted mono">{result.latency_ms} ms</span>
                <span className="soc-badge muted">{result.tool_calls?.length || 0} tool call(s)</span>
              </div>

              {result.fallback_reason && (
                <div className="soc-banner">Offline deterministic fallback active: {result.fallback_reason}</div>
              )}

              <div style={{ whiteSpace: 'pre-wrap', background: 'var(--bg-primary)', padding: '0.85rem', borderRadius: 6, border: '1px solid var(--glass-border)' }}>
                {result.answer}
              </div>

              {result.tool_calls?.length > 0 && (
                <div>
                  <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 4 }}>
                    Executed Tool Trace
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    {result.tool_calls.map((tc, i) => (
                      <div key={i} className="mono" style={{ padding: '0.45rem 0.65rem', background: 'var(--bg-primary)', borderRadius: 4, fontSize: '0.75rem', border: '1px solid var(--glass-border)' }}>
                        <span style={{ color: 'var(--accent-blue)' }}>{tc.tool}</span>({JSON.stringify(tc.args)})
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {result.evidence_refs?.length > 0 && (
                <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
                  <strong>Evidence Refs:</strong> <span className="mono">{result.evidence_refs.join(', ')}</span>
                </div>
              )}
            </motion.div>
          )}
        </div>

        <div className="soc-panel">
          <div className="soc-panel-header">
            <h3 className="soc-panel-title">Human Approval Queue</h3>
            <span className="soc-badge medium">{approvals.filter((a) => a.status === 'pending').length} pending</span>
          </div>
          {approvals.length === 0 ? (
            <div className="soc-empty">No approval requests in queue.</div>
          ) : (
            <div className="soc-table-wrap">
              <table className="soc-table">
                <thead>
                  <tr><th>ID</th><th>Action</th><th>Rationale</th><th>Status</th><th>Decision</th></tr>
                </thead>
                <tbody>
                  {approvals.map((ap) => (
                    <tr key={ap.id}>
                      <td className="mono">#{ap.id}</td>
                      <td><code>{ap.action_type}</code></td>
                      <td style={{ maxWidth: 220, color: 'var(--text-secondary)' }}>{ap.rationale}</td>
                      <td><span className={`soc-badge ${ap.status}`}>{ap.status}</span></td>
                      <td>
                        {ap.status === 'pending' ? (
                          <div style={{ display: 'flex', gap: 4 }}>
                            <button className="soc-btn primary" style={{ padding: '0.25rem 0.5rem', fontSize: '0.74rem' }} onClick={() => handleApproval(ap.id, 'approved')}>Approve</button>
                            <button className="soc-btn danger" style={{ padding: '0.25rem 0.5rem', fontSize: '0.74rem' }} onClick={() => handleApproval(ap.id, 'rejected')}>Reject</button>
                          </div>
                        ) : (
                          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{ap.decided_by}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="soc-panel">
        <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Agent Execution Audit Log ({runs.length})</h3>
        {runs.length === 0 ? (
          <div className="soc-empty">No agent runs recorded.</div>
        ) : (
          <div className="soc-table-wrap">
            <table className="soc-table">
              <thead>
                <tr><th>ID</th><th>Agent</th><th>Trigger</th><th>Mode</th><th>Input</th><th>Latency</th><th>Timestamp</th></tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="mono">#{r.id}</td>
                    <td><code>{r.agent_name}</code></td>
                    <td>{r.trigger_type}</td>
                    <td><span className="soc-badge muted">{r.mode}</span></td>
                    <td style={{ maxWidth: 320, color: 'var(--text-secondary)' }}>{r.input_summary}</td>
                    <td className="mono">{r.latency_ms} ms</td>
                    <td style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{new Date(r.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export default AIOperationsPage;
