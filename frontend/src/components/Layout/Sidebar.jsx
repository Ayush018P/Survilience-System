import React from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  Bot,
  Camera,
  Cpu,
  KeyRound,
  Settings,
  Shield,
  ShieldAlert,
  X,
} from 'lucide-react';
import './Layout.css';

const NAV_GROUPS = [
  {
    label: 'Operations',
    items: [
      { name: 'Security Overview', path: '/overview', icon: Activity },
      { name: 'Live Monitoring', path: '/monitoring', icon: Camera },
      { name: 'Incident Center', path: '/incidents', icon: ShieldAlert },
    ],
  },
  {
    label: 'Intelligence',
    items: [
      { name: 'AI Operations', path: '/ai-ops', icon: Bot },
      { name: 'Model Lab', path: '/models', icon: Cpu },
    ],
  },
  {
    label: 'Governance',
    items: [
      { name: 'Access & Zones', path: '/access', icon: KeyRound },
      { name: 'System Settings', path: '/settings', icon: Settings },
    ],
  },
];

const Sidebar = ({ isOpen, closeSidebar }) => {
  const location = useLocation();

  return (
    <aside className={`sidebar ${isOpen ? 'open' : ''}`}>
      <div className="sidebar-header" style={{ justifyContent: 'space-between', width: '100%' }}>
        <div className="logo" style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
          <div
            style={{
              width: 28,
              height: 28,
              borderRadius: 6,
              background: 'rgba(14, 165, 233, 0.12)',
              border: '1px solid rgba(56, 189, 248, 0.35)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#38bdf8',
            }}
          >
            <Shield size={15} />
          </div>
          <div>
            <div style={{ fontSize: '0.95rem', fontWeight: 600, letterSpacing: '-0.02em', color: 'var(--text-primary)' }}>
              NeuroGuard <span style={{ color: 'var(--accent-blue)' }}>AI</span>
            </div>
            <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
              Edge SecOps
            </div>
          </div>
        </div>
        <button
          className="mobile-close-btn"
          onClick={closeSidebar}
          style={{ display: 'none', color: 'var(--text-secondary)' }}
          aria-label="Close navigation"
        >
          <X size={18} />
        </button>
      </div>

      <nav className="sidebar-nav" style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div
              style={{
                fontSize: '0.67rem',
                fontWeight: 600,
                textTransform: 'uppercase',
                letterSpacing: '0.07em',
                color: 'var(--text-muted)',
                padding: '0 0.75rem 0.4rem',
              }}
            >
              {group.label}
            </div>
            <ul>
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = location.pathname === item.path;
                return (
                  <li key={item.path} style={{ position: 'relative' }}>
                    <NavLink
                      to={item.path}
                      onClick={closeSidebar}
                      className={`nav-link ${active ? 'active' : ''}`}
                      style={{ position: 'relative', zIndex: 1, padding: '0.55rem 0.75rem', fontSize: '0.84rem', gap: '0.65rem' }}
                    >
                      {active && (
                        <motion.span
                          layoutId="sidebarActivePill"
                          transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                          style={{
                            position: 'absolute',
                            inset: 0,
                            background: 'rgba(56, 189, 248, 0.1)',
                            border: '1px solid rgba(56, 189, 248, 0.22)',
                            borderRadius: 6,
                            zIndex: -1,
                          }}
                        />
                      )}
                      <Icon size={16} />
                      <span>{item.name}</span>
                    </NavLink>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
    </aside>
  );
};

export default Sidebar;
