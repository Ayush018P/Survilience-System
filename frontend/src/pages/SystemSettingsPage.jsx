import React, { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import apiClient from '../api/client';
import { useAuth } from '../context/AuthContext';
import './SocPages.css';

const SystemSettingsPage = () => {
  const { user } = useAuth();
  const [settingsData, setSettingsData] = useState(null);
  const [health, setHealth] = useState(null);
  const [appUsers, setAppUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [newUser, setNewUser] = useState({ name: '', email: '', password: '', role: 'operator' });

  const loadSettings = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const [sRes, hRes] = await Promise.all([apiClient.get('/settings'), apiClient.get('/health')]);
      setSettingsData(sRes.data || {});
      setHealth(hRes.data || {});
      if (user?.role === 'admin') {
        const uRes = await apiClient.get('/auth/users');
        setAppUsers(Array.isArray(uRes.data) ? uRes.data : []);
      }
    } catch (err) {
      const msg = err.response?.data?.detail || 'Failed to load settings';
      setLoadError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSettings();
  }, [user?.role]);

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    try {
      const res = await apiClient.put('/settings', {
        recognition_threshold: Number(settingsData.recognition_threshold),
        snn_weight: Number(settingsData.snn_weight),
        min_face_size: Number(settingsData.min_face_size),
        num_spike_steps: Number(settingsData.num_spike_steps),
        inference_mode: settingsData.inference_mode,
        offline_only_mode: settingsData.offline_only_mode,
        data_retention_days: Number(settingsData.data_retention_days),
      });
      setSettingsData(res.data);
      toast.success('System settings updated');
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Update failed (Admin required)');
    }
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    try {
      await apiClient.post('/auth/users', newUser);
      toast.success('Application user created');
      setNewUser({ name: '', email: '', password: '', role: 'operator' });
      loadSettings();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to create user');
    }
  };

  const handleDeleteUser = async (id) => {
    try {
      await apiClient.delete(`/auth/users/${id}`);
      toast.success('User removed');
      loadSettings();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to delete user');
    }
  };

  return (
    <div className="soc-page">
      <div className="soc-header">
        <div>
          <h2>System Settings</h2>
          <div className="soc-subtitle">AI thresholds, LLM provider mode, RBAC accounts, and service diagnostics</div>
        </div>
      </div>

      {loading && !settingsData ? (
        <div className="soc-panel">
          <div className="soc-empty">Loading system settings...</div>
        </div>
      ) : loadError && !settingsData ? (
        <div className="soc-panel">
          <div className="soc-empty">
            {loadError}{' '}
            <button className="soc-btn" style={{ marginLeft: '0.75rem' }} onClick={loadSettings}>Retry</button>
          </div>
        </div>
      ) : (
        <>

      <div className="soc-grid-2">
        <div className="soc-panel">
          <h3 className="soc-panel-title" style={{ marginBottom: '0.8rem' }}>Inference & Operational Configuration</h3>
          <form onSubmit={handleSaveSettings} style={{ display: 'flex', flexDirection: 'column', gap: '0.7rem', fontSize: '0.83rem' }}>
            <label>
              Default Inference Mode
              <select className="soc-select" style={{ width: '100%', marginTop: 4 }} value={settingsData.inference_mode} onChange={(e) => setSettingsData({ ...settingsData, inference_mode: e.target.value })}>
                <option value="adaptive_hybrid">adaptive_hybrid</option>
                <option value="static_hybrid">static_hybrid</option>
                <option value="cnn_baseline">cnn_baseline</option>
                <option value="snn_only">snn_only</option>
              </select>
            </label>
            <div style={{ display: 'flex', gap: '0.6rem' }}>
              <label style={{ flex: 1 }}>
                Recognition Threshold
                <input className="soc-input" style={{ width: '100%', marginTop: 4 }} type="number" step="0.01" min="0.1" max="0.99" value={settingsData.recognition_threshold} onChange={(e) => setSettingsData({ ...settingsData, recognition_threshold: e.target.value })} />
              </label>
              <label style={{ flex: 1 }}>
                SNN Weight
                <input className="soc-input" style={{ width: '100%', marginTop: 4 }} type="number" step="0.05" min="0" max="1" value={settingsData.snn_weight} onChange={(e) => setSettingsData({ ...settingsData, snn_weight: e.target.value })} />
              </label>
            </div>
            <div style={{ display: 'flex', gap: '0.6rem' }}>
              <label style={{ flex: 1 }}>
                Min Face Size (px)
                <input className="soc-input" style={{ width: '100%', marginTop: 4 }} type="number" min="20" max="200" value={settingsData.min_face_size} onChange={(e) => setSettingsData({ ...settingsData, min_face_size: e.target.value })} />
              </label>
              <label style={{ flex: 1 }}>
                Data Retention (days)
                <input className="soc-input" style={{ width: '100%', marginTop: 4 }} type="number" min="1" max="365" value={settingsData.data_retention_days} onChange={(e) => setSettingsData({ ...settingsData, data_retention_days: e.target.value })} />
              </label>
            </div>
            <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <input type="checkbox" checked={settingsData.offline_only_mode} onChange={(e) => setSettingsData({ ...settingsData, offline_only_mode: e.target.checked })} />
              Enforce Offline-Only Deterministic Mode (disable external LLM calls)
            </label>
            <button type="submit" className="soc-btn primary" disabled={user?.role !== 'admin'}>
              {user?.role === 'admin' ? 'Save Configuration' : 'Admin Role Required to Edit'}
            </button>
          </form>
        </div>

        <div className="soc-panel">
          <h3 className="soc-panel-title" style={{ marginBottom: '0.8rem' }}>Service Diagnostics</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem', fontSize: '0.84rem' }}>
            <div><strong>API Status:</strong> <span className="soc-badge ok">{health?.status}</span></div>
            <div><strong>Database:</strong> {health?.database}</div>
            <div><strong>Cache / PubSub:</strong> {health?.redis}</div>
            <div><strong>AI Pipeline:</strong> {health?.ai_pipeline}</div>
            <div><strong>Uptime:</strong> {health?.uptime_seconds ? `${Math.round(health.uptime_seconds)}s` : '—'}</div>
            <div><strong>External LLM Provider:</strong> {settingsData.groq_configured ? `Configured (${settingsData.llm_model})` : 'Not configured (Offline deterministic active)'}</div>
          </div>
        </div>
      </div>

      {user?.role === 'admin' && (
        <div className="soc-panel">
          <h3 className="soc-panel-title" style={{ marginBottom: '0.8rem' }}>Application Users & RBAC ({appUsers.length})</h3>
          <div className="soc-grid-2">
            <div className="soc-table-wrap">
              <table className="soc-table">
                <thead><tr><th>Name</th><th>Email</th><th>Role</th><th></th></tr></thead>
                <tbody>
                  {appUsers.map((u) => (
                    <tr key={u.id}>
                      <td>{u.name}</td>
                      <td>{u.email}</td>
                      <td><span className="soc-badge info">{u.role}</span></td>
                      <td>
                        {u.id !== user.id && (
                          <button className="soc-btn danger" style={{ padding: '0.2rem 0.5rem' }} onClick={() => handleDeleteUser(u.id)}>Remove</button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <form onSubmit={handleCreateUser} style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
              <input className="soc-input" placeholder="Full Name" value={newUser.name} onChange={(e) => setNewUser({ ...newUser, name: e.target.value })} required />
              <input className="soc-input" type="email" placeholder="Work Email" value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} required />
              <input className="soc-input" type="password" placeholder="Password (min 8 chars)" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} required />
              <select className="soc-select" value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
                <option value="operator">operator</option>
                <option value="viewer">viewer</option>
                <option value="admin">admin</option>
              </select>
              <button type="submit" className="soc-btn primary">Create Operator Account</button>
            </form>
          </div>
        </div>
      )}
        </>
      )}
    </div>
  );
};

export default SystemSettingsPage;

