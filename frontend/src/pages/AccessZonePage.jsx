import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Trash2 } from 'lucide-react';
import toast from 'react-hot-toast';
import apiClient from '../api/client';
import './SocPages.css';

const AccessZonePage = () => {
  const [tab, setTab] = useState('subjects');
  const [subjects, setSubjects] = useState([]);
  const [cameras, setCameras] = useState([]);
  const [zones, setZones] = useState([]);
  const [policies, setPolicies] = useState([]);
  const [search, setSearch] = useState('');

  const [enrollForm, setEnrollForm] = useState({
    name: '',
    employee_id: '',
    department: '',
    role: 'employee',
    zone_access_level: 'public',
    risk_level: 0,
  });
  const [photos, setPhotos] = useState([]);
  const [enrolling, setEnrolling] = useState(false);

  const [camForm, setCamForm] = useState({ name: '', rtsp_url: '', location: '' });
  const [zoneForm, setZoneForm] = useState({ name: '', access_level: 'restricted', description: '' });
  const [policyForm, setPolicyForm] = useState({
    name: '',
    zone_name: 'Main Lobby',
    required_access_level: 'public',
    allow_unidentified: true,
    allowed_start_hour: 0,
    allowed_end_hour: 23,
    risk_threshold: 50,
  });

  const loadAll = async () => {
    try {
      const [sRes, cRes, zRes, pRes] = await Promise.all([
        apiClient.get(`/users${search ? `?search=${encodeURIComponent(search)}` : ''}`),
        apiClient.get('/cameras'),
        apiClient.get('/policies/zones'),
        apiClient.get('/policies'),
      ]);
      setSubjects(sRes.data?.subjects || []);
      setCameras(cRes.data || []);
      setZones(zRes.data || []);
      setPolicies(pRes.data || []);
    } catch {
      toast.error('Failed to load access management data');
    }
  };

  useEffect(() => {
    loadAll();
  }, [search]);

  const handleEnroll = async (e) => {
    e.preventDefault();
    if (photos.length === 0) return toast.error('Select at least 1 consented face image');
    setEnrolling(true);
    try {
      const fd = new FormData();
      Object.entries(enrollForm).forEach(([k, v]) => fd.append(k, String(v)));
      Array.from(photos).forEach((f) => fd.append('photos', f));
      await apiClient.post('/users/register', fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      toast.success('Subject enrolled with biometric templates');
      setEnrollForm({ name: '', employee_id: '', department: '', role: 'employee', zone_access_level: 'public', risk_level: 0 });
      setPhotos([]);
      setTab('subjects');
      loadAll();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Enrollment failed');
    } finally {
      setEnrolling(false);
    }
  };

  const handleDeleteSubject = async (id, name) => {
    if (!window.confirm(`Purge subject "${name}" and all associated biometric templates?`)) return;
    try {
      await apiClient.delete(`/users/${id}`);
      toast.success('Subject and biometric templates purged');
      loadAll();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Purge failed');
    }
  };

  const handleAddCamera = async (e) => {
    e.preventDefault();
    try {
      await apiClient.post('/cameras', camForm);
      toast.success('Camera added');
      setCamForm({ name: '', rtsp_url: '', location: '' });
      loadAll();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to add camera');
    }
  };

  const handleDeleteCamera = async (id) => {
    try {
      await apiClient.delete(`/cameras/${id}`);
      toast.success('Camera removed');
      loadAll();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to remove camera');
    }
  };

  const handleAddZone = async (e) => {
    e.preventDefault();
    try {
      await apiClient.post('/policies/zones', zoneForm);
      toast.success('Zone created');
      setZoneForm({ name: '', access_level: 'restricted', description: '' });
      loadAll();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to create zone');
    }
  };

  const handleAddPolicy = async (e) => {
    e.preventDefault();
    try {
      await apiClient.post('/policies', policyForm);
      toast.success('Access policy created');
      setPolicyForm({ ...policyForm, name: '' });
      loadAll();
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to create policy');
    }
  };

  const tabs = [
    { id: 'subjects', label: `Enrolled Subjects (${subjects.length})` },
    { id: 'enroll', label: 'Enroll Subject' },
    { id: 'cameras', label: `Cameras (${cameras.length})` },
    { id: 'zones', label: `Zones & Policies (${policies.length})` },
  ];

  return (
    <div className="soc-page">
      <div className="soc-header">
        <div>
          <h2>Access & Zone Management</h2>
          <div className="soc-subtitle">Authorized biometric subjects (separate from application operators), cameras, zones, and access policies</div>
        </div>
      </div>

      <div className="soc-tabs">
        {tabs.map((t) => (
          <button key={t.id} className={`soc-tab ${tab === t.id ? 'active' : ''}`} onClick={() => setTab(t.id)}>
            {tab === t.id && (
              <motion.span layoutId="accessTabPill" className="soc-tab-pill" transition={{ type: 'spring', stiffness: 450, damping: 32 }} />
            )}
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'subjects' && (
        <div className="soc-panel">
          <div className="soc-panel-header">
            <h3 className="soc-panel-title">Biometric Subjects Directory</h3>
            <input className="soc-input" placeholder="Search name or ID..." value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className="soc-table-wrap">
            <table className="soc-table">
              <thead>
                <tr><th>ID</th><th>Subject</th><th>Badge ID</th><th>Department</th><th>Clearance</th><th>Risk</th><th>Templates</th><th></th></tr>
              </thead>
              <tbody>
                {subjects.map((s) => (
                  <tr key={s.id}>
                    <td className="mono">#{s.id}</td>
                    <td><strong>{s.name}</strong></td>
                    <td><code>{s.employee_id}</code></td>
                    <td>{s.department}</td>
                    <td><span className="soc-badge info">{s.zone_access_level}</span></td>
                    <td className="mono">{s.risk_level}</td>
                    <td className="mono">{s.embedding_count} {s.has_centroid ? '· centroid' : ''}</td>
                    <td>
                      <button className="soc-btn danger" style={{ padding: '0.25rem 0.5rem', fontSize: '0.74rem' }} onClick={() => handleDeleteSubject(s.id, s.name)}>
                        <Trash2 size={12} /> Purge
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'enroll' && (
        <div className="soc-panel" style={{ maxWidth: 620 }}>
          <h3 className="soc-panel-title" style={{ marginBottom: '0.85rem' }}>Authorized Subject Enrollment</h3>
          <form onSubmit={handleEnroll} style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
            <input className="soc-input" placeholder="Full Name" value={enrollForm.name} onChange={(e) => setEnrollForm({ ...enrollForm, name: e.target.value })} required />
            <input className="soc-input" placeholder="Employee / Badge ID" value={enrollForm.employee_id} onChange={(e) => setEnrollForm({ ...enrollForm, employee_id: e.target.value })} required />
            <input className="soc-input" placeholder="Department" value={enrollForm.department} onChange={(e) => setEnrollForm({ ...enrollForm, department: e.target.value })} required />
            <div style={{ display: 'flex', gap: '0.75rem' }}>
              <select className="soc-select" style={{ flex: 1 }} value={enrollForm.zone_access_level} onChange={(e) => setEnrollForm({ ...enrollForm, zone_access_level: e.target.value })}>
                <option value="public">Clearance: Public</option>
                <option value="restricted">Clearance: Restricted</option>
                <option value="high_security">Clearance: High Security</option>
              </select>
              <input className="soc-input" type="number" min={0} max={100} placeholder="Risk (0-100)" value={enrollForm.risk_level} onChange={(e) => setEnrollForm({ ...enrollForm, risk_level: Number(e.target.value) })} />
            </div>
            <label style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
              Consented Face Images (JPEG/PNG):
              <input type="file" multiple accept="image/*" onChange={(e) => setPhotos(e.target.files)} style={{ display: 'block', marginTop: 6 }} />
            </label>
            <button type="submit" className="soc-btn primary" disabled={enrolling}>{enrolling ? 'Extracting Embeddings...' : 'Enroll Subject'}</button>
          </form>
        </div>
      )}

      {tab === 'cameras' && (
        <div className="soc-grid-2">
          <div className="soc-panel">
            <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Configured RTSP Cameras</h3>
            {cameras.length === 0 ? <div className="soc-empty">No RTSP cameras configured.</div> : (
              <table className="soc-table">
                <thead><tr><th>Name</th><th>Location</th><th>RTSP URL</th><th></th></tr></thead>
                <tbody>
                  {cameras.map((c) => (
                    <tr key={c.id}>
                      <td>{c.name}</td>
                      <td>{c.location || '—'}</td>
                      <td><code>{c.rtsp_url}</code></td>
                      <td><button className="soc-btn danger" style={{ padding: '0.25rem 0.5rem', fontSize: '0.74rem' }} onClick={() => handleDeleteCamera(c.id)}>Remove</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          <div className="soc-panel">
            <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Register RTSP Camera</h3>
            <form onSubmit={handleAddCamera} style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
              <input className="soc-input" placeholder="Camera Name" value={camForm.name} onChange={(e) => setCamForm({ ...camForm, name: e.target.value })} required />
              <input className="soc-input" placeholder="rtsp://user:pass@ip:554/stream" value={camForm.rtsp_url} onChange={(e) => setCamForm({ ...camForm, rtsp_url: e.target.value })} required />
              <input className="soc-input" placeholder="Zone / Location" value={camForm.location} onChange={(e) => setCamForm({ ...camForm, location: e.target.value })} />
              <button type="submit" className="soc-btn primary">Register Camera</button>
            </form>
          </div>
        </div>
      )}

      {tab === 'zones' && (
        <div className="soc-grid-2">
          <div className="soc-panel">
            <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Facility Zones</h3>
            <table className="soc-table" style={{ marginBottom: '1rem' }}>
              <thead><tr><th>Zone</th><th>Clearance</th><th>Description</th></tr></thead>
              <tbody>
                {zones.map((z) => (
                  <tr key={z.id}><td>{z.name}</td><td><span className="soc-badge info">{z.access_level}</span></td><td style={{ color: 'var(--text-secondary)' }}>{z.description || '—'}</td></tr>
                ))}
              </tbody>
            </table>
            <form onSubmit={handleAddZone} style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
              <input className="soc-input" placeholder="New Zone Name" value={zoneForm.name} onChange={(e) => setZoneForm({ ...zoneForm, name: e.target.value })} required />
              <select className="soc-select" value={zoneForm.access_level} onChange={(e) => setZoneForm({ ...zoneForm, access_level: e.target.value })}>
                <option value="public">public</option>
                <option value="restricted">restricted</option>
                <option value="high_security">high_security</option>
              </select>
              <button type="submit" className="soc-btn primary">Add Zone</button>
            </form>
          </div>

          <div className="soc-panel">
            <h3 className="soc-panel-title" style={{ marginBottom: '0.75rem' }}>Deterministic Access Policies</h3>
            <table className="soc-table" style={{ marginBottom: '1rem' }}>
              <thead><tr><th>Policy</th><th>Zone</th><th>Level</th><th>Hours</th></tr></thead>
              <tbody>
                {policies.map((p) => (
                  <tr key={p.id}>
                    <td>{p.name}</td>
                    <td>{p.zone_name}</td>
                    <td><code>{p.required_access_level}</code></td>
                    <td className="mono">{p.allowed_start_hour}:00–{p.allowed_end_hour}:00</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <form onSubmit={handleAddPolicy} style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              <input className="soc-input" placeholder="Policy Name" value={policyForm.name} onChange={(e) => setPolicyForm({ ...policyForm, name: e.target.value })} required />
              <div style={{ display: 'flex', gap: '0.5rem' }}>
                <select className="soc-select" style={{ flex: 1 }} value={policyForm.zone_name} onChange={(e) => setPolicyForm({ ...policyForm, zone_name: e.target.value })}>
                  {zones.map((z) => <option key={z.id} value={z.name}>{z.name}</option>)}
                </select>
                <select className="soc-select" value={policyForm.required_access_level} onChange={(e) => setPolicyForm({ ...policyForm, required_access_level: e.target.value })}>
                  <option value="public">public</option>
                  <option value="restricted">restricted</option>
                  <option value="high_security">high_security</option>
                </select>
              </div>
              <button type="submit" className="soc-btn primary">Create Policy</button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default AccessZonePage;
