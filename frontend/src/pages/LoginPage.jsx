import React, { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Cpu, Lock, Shield, ShieldCheck } from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '../context/AuthContext';

const LoginPage = () => {
  const { isAuthenticated, initialized, login, setupAdmin, loading } = useAuth();
  const navigate = useNavigate();
  const [submitting, setSubmitting] = useState(false);
  const [formData, setFormData] = useState({
    organizationName: 'NeuroGuard Operations',
    name: '',
    email: '',
    password: '',
  });

  if (!loading && isAuthenticated) {
    return <Navigate to="/overview" replace />;
  }

  const isSetupMode = !initialized;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isSetupMode && formData.password.length < 8) {
      toast.error('Password must be at least 8 characters');
      return;
    }

    setSubmitting(true);
    const ok = isSetupMode
      ? await setupAdmin(formData.organizationName, formData.name, formData.email, formData.password)
      : await login(formData.email, formData.password);
    setSubmitting(false);

    if (ok) navigate('/overview');
  };

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))',
        background: 'var(--bg-primary)',
      }}
    >
      {/* Left: Architecture & Security Posture */}
      <div
        style={{
          padding: '3rem',
          background: 'var(--bg-rail)',
          borderRight: '1px solid var(--glass-border)',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.7rem' }}>
          <div
            style={{
              width: 32,
              height: 32,
              borderRadius: 6,
              background: 'rgba(56, 189, 248, 0.12)',
              border: '1px solid rgba(56, 189, 248, 0.3)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#38bdf8',
            }}
          >
            <Shield size={17} />
          </div>
          <div>
            <div style={{ fontWeight: 600, fontSize: '1.05rem' }}>NeuroGuard AI</div>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
              Autonomous Edge Intelligence
            </div>
          </div>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
          style={{ maxWidth: 460, margin: '2rem 0' }}
        >
          <h1 style={{ fontSize: '1.75rem', lineHeight: 1.25, marginBottom: '0.85rem' }}>
            Controlled-Access Security Operations
          </h1>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: '1.75rem' }}>
            Local hybrid CNN–SNN perception, deterministic zone access policies, and auditable AI triage workflows designed for human-supervised pilot deployments.
          </p>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem', fontSize: '0.83rem' }}>
            <div style={{ display: 'flex', gap: '0.7rem', alignItems: 'flex-start' }}>
              <Cpu size={16} color="#38bdf8" style={{ marginTop: 2, flexShrink: 0 }} />
              <div>
                <strong style={{ color: 'var(--text-primary)' }}>Hybrid CNN–SNN Inference</strong>
                <div style={{ color: 'var(--text-muted)' }}>MTCNN + FaceNet 512-d embeddings + Poisson-encoded LIF spiking classification with selective quality gating.</div>
              </div>
            </div>
            <div style={{ display: 'flex', gap: '0.7rem', alignItems: 'flex-start' }}>
              <ShieldCheck size={16} color="#10b981" style={{ marginTop: 2, flexShrink: 0 }} />
              <div>
                <strong style={{ color: 'var(--text-primary)' }}>Deterministic Policy & Human Approvals</strong>
                <div style={{ color: 'var(--text-muted)' }}>Explicit zone clearances and operator authorization gates for consequential actions.</div>
              </div>
            </div>
            <div style={{ display: 'flex', gap: '0.7rem', alignItems: 'flex-start' }}>
              <Lock size={16} color="#a1a1aa" style={{ marginTop: 2, flexShrink: 0 }} />
              <div>
                <strong style={{ color: 'var(--text-primary)' }}>Local Biometric Isolation</strong>
                <div style={{ color: 'var(--text-muted)' }}>Zero raw biometric images or embeddings transmitted to external LLM services.</div>
              </div>
            </div>
          </div>
        </motion.div>

        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
          NeuroGuard AI · Role-Based Access Control (Admin / Operator / Viewer)
        </div>
      </div>

      {/* Right: Auth Card */}
      <div className="flex-center" style={{ padding: '2rem' }}>
        <motion.div
          initial={{ opacity: 0, scale: 0.98 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.25 }}
          className="glass-card"
          style={{ width: '100%', maxWidth: 400, padding: '2rem' }}
        >
          <div style={{ marginBottom: '1.5rem' }}>
            <h2 style={{ fontSize: '1.25rem', marginBottom: '0.25rem' }}>
              {isSetupMode ? 'Initialize Administrator' : 'Operator Sign In'}
            </h2>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
              {isSetupMode
                ? 'Configure your organization and first administrator account.'
                : 'Authenticate with your organization credentials.'}
            </p>
          </div>

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem' }}>
            {isSetupMode && (
              <>
                <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                  Organization Name
                  <input
                    type="text"
                    className="glass-input"
                    style={{ marginTop: 4 }}
                    value={formData.organizationName}
                    onChange={(e) => setFormData({ ...formData, organizationName: e.target.value })}
                    required
                  />
                </label>
                <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                  Administrator Name
                  <input
                    type="text"
                    className="glass-input"
                    style={{ marginTop: 4 }}
                    placeholder="Full Name"
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    required
                  />
                </label>
              </>
            )}

            <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
              Work Email
              <input
                type="email"
                className="glass-input"
                style={{ marginTop: 4 }}
                placeholder="operator@organization.local"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                required
              />
            </label>

            <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
              Password
              <input
                type="password"
                className="glass-input"
                style={{ marginTop: 4 }}
                placeholder={isSetupMode ? 'Minimum 8 characters' : '••••••••'}
                value={formData.password}
                onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                required
              />
            </label>

            <button
              type="submit"
              className="btn-primary w-100"
              style={{ marginTop: '0.5rem', padding: '0.68rem' }}
              disabled={submitting}
            >
              {submitting
                ? 'Authenticating...'
                : isSetupMode
                ? 'Create Administrator & Launch'
                : 'Sign In'}
            </button>
          </form>
        </motion.div>
      </div>
    </div>
  );
};

export default LoginPage;
