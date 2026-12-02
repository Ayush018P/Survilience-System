import React from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { LogOut, Menu, Shield, Video, VideoOff } from 'lucide-react';
import { useSurveillance } from '../../context/SurveillanceContext';
import { useAuth } from '../../context/AuthContext';
import './Layout.css';

const ROUTE_TITLES = {
  '/overview': 'Security Overview',
  '/monitoring': 'Live Monitoring',
  '/incidents': 'Incident Center',
  '/ai-ops': 'AI Operations',
  '/access': 'Access & Zone Management',
  '/models': 'Model Lab',
  '/settings': 'System Settings',
};

const Topbar = ({ toggleSidebar }) => {
  const { isStreaming, toggleSurveillance, wsStatus } = useSurveillance();
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const title = ROUTE_TITLES[location.pathname] || 'NeuroGuard AI';

  return (
    <header
      className="topbar"
      style={{
        height: 'var(--topbar-height)',
        background: 'var(--bg-rail)',
        borderBottom: '1px solid var(--glass-border)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 1.5rem',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
        <button
          className="mobile-menu-btn"
          onClick={toggleSidebar}
          style={{ color: 'var(--text-primary)', display: 'none' }}
          aria-label="Open menu"
        >
          <Menu size={20} />
        </button>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
          <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>NeuroGuard</span>
          <span style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>/</span>
          <h1 style={{ fontSize: '0.92rem', fontWeight: 600, margin: 0 }}>{title}</h1>
        </div>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
        <button
          onClick={toggleSurveillance}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '0.45rem',
            padding: '0.35rem 0.75rem',
            borderRadius: 6,
            fontSize: '0.78rem',
            fontWeight: 500,
            background: isStreaming ? 'rgba(16, 185, 129, 0.1)' : 'var(--bg-elevated)',
            border: `1px solid ${isStreaming ? 'rgba(16, 185, 129, 0.3)' : 'var(--glass-border)'}`,
            color: isStreaming ? '#34d399' : 'var(--text-secondary)',
            transition: 'all 0.15s ease',
          }}
        >
          {isStreaming ? (
            <>
              <span className="live-dot" />
              <Video size={14} />
              <span>Feed Live ({wsStatus})</span>
            </>
          ) : (
            <>
              <VideoOff size={14} />
              <span>Feed Idle</span>
            </>
          )}
        </button>

        <div style={{ height: 20, width: 1, background: 'var(--glass-border)' }} />

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
          <div
            style={{
              width: 28,
              height: 28,
              borderRadius: 6,
              background: 'var(--bg-elevated)',
              border: '1px solid var(--glass-border)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: 'var(--accent-blue)',
            }}
          >
            <Shield size={14} />
          </div>
          <div style={{ lineHeight: 1.2 }}>
            <div style={{ fontSize: '0.8rem', fontWeight: 500, color: 'var(--text-primary)' }}>{user?.name || 'Operator'}</div>
            <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
              {user?.role || 'viewer'}
            </div>
          </div>
          <button
            onClick={() => { logout(); navigate('/login'); }}
            title="Sign Out"
            style={{
              marginLeft: '0.25rem',
              padding: '0.35rem 0.45rem',
              borderRadius: 6,
              border: '1px solid var(--glass-border)',
              color: 'var(--text-secondary)',
              display: 'flex',
              alignItems: 'center',
            }}
          >
            <LogOut size={14} />
          </button>
        </div>
      </div>
    </header>
  );
};

export default Topbar;
