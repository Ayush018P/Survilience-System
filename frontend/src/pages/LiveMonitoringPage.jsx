import React, { useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { Camera, Moon, Play, Square, Wifi } from 'lucide-react';
import apiClient from '../api/client';
import { useSurveillance } from '../context/SurveillanceContext';
import './SocPages.css';

const INFERENCE_MODES = [
  { value: 'adaptive_hybrid', label: 'Adaptive Hybrid (Conditional SNN)' },
  { value: 'static_hybrid', label: 'Static Hybrid (CNN + SNN)' },
  { value: 'cnn_baseline', label: 'CNN Baseline (FaceNet Cosine)' },
  { value: 'snn_only', label: 'SNN Recognition (over CNN Embeddings)' },
];

const LiveMonitoringPage = () => {
  const {
    isStreaming,
    streamError,
    systemStats,
    faces,
    threats,
    videoRef,
    toggleSurveillance,
    lowLightMode,
    setLowLightMode,
    activeCameraId,
    setActiveCameraId,
    inferenceMode,
    setInferenceMode,
    activeZone,
    setActiveZone,
    wsStatus,
  } = useSurveillance();

  const localVideoRef = useRef(null);
  const overlayCanvasRef = useRef(null);
  const [cameras, setCameras] = useState([]);
  const [zones, setZones] = useState([]);

  useEffect(() => {
    Promise.all([apiClient.get('/cameras'), apiClient.get('/policies/zones')])
      .then(([cRes, zRes]) => {
        setCameras(cRes.data || []);
        setZones(zRes.data || []);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    const syncStream = () => {
      if (localVideoRef.current && videoRef.current?.srcObject) {
        if (localVideoRef.current.srcObject !== videoRef.current.srcObject) {
          localVideoRef.current.srcObject = videoRef.current.srcObject;
        }
      } else if (localVideoRef.current && !isStreaming) {
        localVideoRef.current.srcObject = null;
      }
    };
    syncStream();
    const id = setInterval(syncStream, 500);
    return () => clearInterval(id);
  }, [isStreaming, videoRef]);

  useEffect(() => {
    const canvas = overlayCanvasRef.current;
    const video = localVideoRef.current;
    if (!canvas || !video || !isStreaming) return;

    const ctx = canvas.getContext('2d');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    const scaleX = canvas.width / 480;
    const scaleY = canvas.height / (480 * ((video.videoHeight || 480) / (video.videoWidth || 640)));

    faces.forEach((f) => {
      const x1 = f.bbox.x1 * scaleX;
      const y1 = f.bbox.y1 * scaleY;
      const w = (f.bbox.x2 - f.bbox.x1) * scaleX;
      const h = (f.bbox.y2 - f.bbox.y1) * scaleY;

      let stroke = '#38bdf8';
      if (f.outcome === 'recognized') stroke = '#10b981';
      else if (f.outcome === 'uncertain' || f.outcome === 'low_quality_rejected') stroke = '#f59e0b';

      ctx.strokeStyle = stroke;
      ctx.lineWidth = 2;
      ctx.strokeRect(x1, y1, w, h);

      const label = `${f.person_name} · ${(f.confidence * 100).toFixed(0)}%`;
      ctx.font = '500 12px Inter, sans-serif';
      const tw = ctx.measureText(label).width;
      ctx.fillStyle = 'rgba(9, 10, 13, 0.88)';
      ctx.fillRect(x1, Math.max(0, y1 - 22), tw + 14, 20);
      ctx.fillStyle = stroke;
      ctx.fillText(label, x1 + 7, Math.max(14, y1 - 7));
    });

    threats.forEach((t) => {
      const x1 = t.bbox.x1 * scaleX;
      const y1 = t.bbox.y1 * scaleY;
      const w = (t.bbox.x2 - t.bbox.x1) * scaleX;
      const h = (t.bbox.y2 - t.bbox.y1) * scaleY;
      ctx.strokeStyle = '#ef4444';
      ctx.lineWidth = 2;
      ctx.strokeRect(x1, y1, w, h);
    });
  }, [faces, threats, isStreaming]);

  return (
    <div className="soc-page">
      <div className="soc-header">
        <div>
          <h2>Live Monitoring</h2>
          <div className="soc-subtitle">
            Edge perception stream · SNN classifies over FaceNet CNN-generated 512-d embeddings
          </div>
        </div>
        <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <span className={`soc-badge ${wsStatus === 'connected' ? 'ok' : wsStatus === 'reconnecting' ? 'medium' : 'muted'}`}>
            <Wifi size={12} /> WS: {wsStatus}
          </span>
          <button className={`soc-btn ${isStreaming ? 'danger' : 'primary'}`} onClick={toggleSurveillance}>
            {isStreaming ? <><Square size={13} /> Stop Stream</> : <><Play size={13} /> Start Stream</>}
          </button>
        </div>
      </div>

      {streamError && <div className="soc-banner">{streamError}</div>}

      <div className="soc-panel" style={{ display: 'flex', gap: '0.85rem', flexWrap: 'wrap', alignItems: 'center' }}>
        <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 6 }}>
          Camera
          <select className="soc-select" value={activeCameraId || ''} onChange={(e) => setActiveCameraId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Local Webcam (Browser)</option>
            {cameras.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.location || 'RTSP'})</option>)}
          </select>
        </label>

        <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 6 }}>
          Zone Policy
          <select className="soc-select" value={activeZone} onChange={(e) => setActiveZone(e.target.value)}>
            {zones.length === 0 ? <option value="Main Lobby">Main Lobby (public)</option> : zones.map((z) => (
              <option key={z.id} value={z.name}>{z.name} ({z.access_level})</option>
            ))}
          </select>
        </label>

        <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 6 }}>
          Mode
          <select className="soc-select" value={inferenceMode} onChange={(e) => setInferenceMode(e.target.value)}>
            {INFERENCE_MODES.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
          </select>
        </label>

        <button className={`soc-btn ${lowLightMode ? 'primary' : ''}`} onClick={() => setLowLightMode(!lowLightMode)}>
          <Moon size={13} /> CLAHE: {lowLightMode ? 'FORCED' : 'AUTO'}
        </button>
      </div>

      <div className="soc-grid-2" style={{ gridTemplateColumns: '2fr 1fr' }}>
        <div className="soc-hud-frame">
          <div className="soc-hud-corner tl" />
          <div className="soc-hud-corner tr" />
          <div className="soc-hud-corner bl" />
          <div className="soc-hud-corner br" />

          {!isStreaming ? (
            <div className="soc-empty">
              <Camera size={34} style={{ marginBottom: 10, opacity: 0.45 }} />
              <div>Camera stream inactive. Click <strong>Start Stream</strong> to run real-time inference.</div>
            </div>
          ) : (
            <div style={{ position: 'relative', width: '100%' }}>
              <video ref={localVideoRef} autoPlay playsInline muted style={{ width: '100%', display: 'block' }} />
              <canvas ref={overlayCanvasRef} style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }} />
            </div>
          )}
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
          <div className="soc-panel">
            <h3 className="soc-panel-title" style={{ marginBottom: '0.65rem' }}>Edge Telemetry</h3>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.65rem', fontSize: '0.82rem' }}>
              <div><div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>THROUGHPUT</div><strong className="mono">{systemStats.fps} FPS</strong></div>
              <div><div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>LATENCY</div><strong className="mono">{systemStats.latency} ms</strong></div>
              <div><div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>ZONE</div><strong>{activeZone}</strong></div>
              <div><div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>MODE</div><code style={{ fontSize: '0.75rem' }}>{inferenceMode}</code></div>
            </div>
          </div>

          <div className="soc-panel" style={{ flex: 1 }}>
            <h3 className="soc-panel-title" style={{ marginBottom: '0.65rem' }}>Detections ({faces.length})</h3>
            {faces.length === 0 ? (
              <div className="soc-empty" style={{ padding: '1.25rem' }}>No faces detected in current frame.</div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                {faces.map((f, idx) => (
                  <motion.div
                    key={idx}
                    initial={{ opacity: 0, x: 6 }}
                    animate={{ opacity: 1, x: 0 }}
                    style={{ border: '1px solid var(--glass-border)', background: 'var(--bg-primary)', borderRadius: 6, padding: '0.7rem', fontSize: '0.8rem' }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                      <strong>{f.person_name}</strong>
                      <span className={`soc-badge ${f.outcome}`}>{f.outcome}</span>
                    </div>
                    <div className="mono" style={{ color: 'var(--text-secondary)', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 4, fontSize: '0.75rem' }}>
                      <span>Conf: {(f.confidence * 100).toFixed(1)}%</span>
                      <span>Qual: {(f.quality_score * 100).toFixed(0)}%</span>
                      <span>Margin: {f.similarity_margin.toFixed(3)}</span>
                      <span>SNN: {f.snn_invoked ? `${f.snn_spikes_ac} spk` : 'Skipped'}</span>
                    </div>
                  </motion.div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default LiveMonitoringPage;
