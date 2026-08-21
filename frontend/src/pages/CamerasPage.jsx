import React, { useState, useEffect } from 'react';
import apiClient from '../api/client';
import { Camera, Plus, Trash2, Video, MapPin, X } from 'lucide-react';
import toast from 'react-hot-toast';

const CamerasPage = () => {
  const [cameras, setCameras] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);
  const [formData, setFormData] = useState({ name: '', rtsp_url: '', location: '' });

  const fetchCameras = async () => {
    try {
      const response = await apiClient.get('/cameras');
      setCameras(response.data);
    } catch (error) {
      toast.error('Failed to load cameras');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchCameras();
  }, []);

  const handleAddCamera = async (e) => {
    e.preventDefault();
    try {
      await apiClient.post('/cameras', formData);
      toast.success('Camera added successfully');
      setShowAddModal(false);
      setFormData({ name: '', rtsp_url: '', location: '' });
      fetchCameras();
    } catch (error) {
      toast.error('Failed to add camera');
    }
  };

  const handleDeleteCamera = async (id) => {
    if (!window.confirm('Are you sure you want to delete this camera?')) return;
    try {
      await apiClient.delete(`/cameras/${id}`);
      toast.success('Camera deleted');
      fetchCameras();
    } catch (error) {
      toast.error('Failed to delete camera');
    }
  };

  return (
    <div className="page-container">
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2rem' }}>
        <div>
          <h2>CCTV / IP Cameras</h2>
          <p className="text-muted">Manage RTSP streams for your organization</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowAddModal(true)} style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Plus size={18} /> Add Camera
        </button>
      </div>

      {loading ? (
        <div className="loading-state">Loading cameras...</div>
      ) : (
        <div className="cameras-grid" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: '1.5rem' }}>
          {cameras.length === 0 ? (
            <div className="empty-state glass-panel" style={{ gridColumn: '1 / -1', padding: '3rem', textAlign: 'center' }}>
              <Video size={48} className="text-muted" style={{ margin: '0 auto 1rem' }} />
              <h3>No Cameras Configured</h3>
              <p className="text-muted">Add an RTSP stream to start monitoring your premises.</p>
            </div>
          ) : (
            cameras.map(camera => (
              <div key={camera.id} className="camera-card glass-panel" style={{ padding: '1.5rem', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                    <div style={{ padding: '0.5rem', background: 'rgba(59, 130, 246, 0.1)', borderRadius: '8px', color: 'var(--accent-blue)' }}>
                      <Camera size={24} />
                    </div>
                    <div>
                      <h3 style={{ fontSize: '1.1rem', margin: 0 }}>{camera.name}</h3>
                      {camera.location && (
                        <span style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
                          <MapPin size={12} /> {camera.location}
                        </span>
                      )}
                    </div>
                  </div>
                  <button onClick={() => handleDeleteCamera(camera.id)} style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', padding: '0.25rem' }}>
                    <Trash2 size={18} />
                  </button>
                </div>
                <div style={{ background: 'rgba(0,0,0,0.2)', padding: '0.75rem', borderRadius: '6px', fontSize: '0.85rem', fontFamily: 'monospace', wordBreak: 'break-all' }}>
                  {camera.rtsp_url}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {showAddModal && (
        <div className="modal-overlay" style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, background: 'rgba(0,0,0,0.7)', zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <div className="modal-content glass-panel" style={{ width: '100%', maxWidth: '500px', padding: '2rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
              <h3 style={{ margin: 0 }}>Add New Camera</h3>
              <button onClick={() => setShowAddModal(false)} style={{ background: 'transparent', border: 'none', color: 'var(--text-primary)', cursor: 'pointer' }}>
                <X size={20} />
              </button>
            </div>
            
            <form onSubmit={handleAddCamera} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div className="form-group">
                <label>Camera Name</label>
                <input type="text" className="form-control" value={formData.name} onChange={e => setFormData({...formData, name: e.target.value})} placeholder="e.g. Front Entrance" required />
              </div>
              <div className="form-group">
                <label>RTSP URL</label>
                <input type="text" className="form-control" value={formData.rtsp_url} onChange={e => setFormData({...formData, rtsp_url: e.target.value})} placeholder="rtsp://admin:pass@192.168.1.100:554/stream1" required />
              </div>
              <div className="form-group">
                <label>Location (Optional)</label>
                <input type="text" className="form-control" value={formData.location} onChange={e => setFormData({...formData, location: e.target.value})} placeholder="e.g. Building A" />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '1rem', marginTop: '1rem' }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowAddModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Save Camera</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default CamerasPage;
