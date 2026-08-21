import React, { useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useSurveillance } from '../../context/SurveillanceContext';
import { User, Video, VideoOff, Menu, LogOut } from 'lucide-react';
import './Layout.css';

const Topbar = ({ toggleSidebar }) => {
  const { user, logout } = useAuth();
  const { isStreaming, toggleSurveillance } = useSurveillance();
  const location = useLocation();
  const [showDropdown, setShowDropdown] = useState(false);
  
  // Format the path to a readable title
  const getPageTitle = () => {
    const path = location.pathname.split('/').pop() || 'Dashboard';
    return path.charAt(0).toUpperCase() + path.slice(1).replace('-', ' ');
  };

  return (
    <header className="topbar glass-panel">
      <div className="topbar-left" style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
        <button className="mobile-menu-btn" onClick={toggleSidebar} style={{ background: 'transparent', border: 'none', color: 'var(--text-primary)', cursor: 'pointer', display: 'none' }}>
          <Menu size={24} />
        </button>
        <h1 className="page-title">{getPageTitle()}</h1>
      </div>
      
      <div className="topbar-right">
        <div className="surveillance-toggle" onClick={toggleSurveillance} style={{
          display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer',
          padding: '0.5rem 1rem', borderRadius: '20px',
          background: isStreaming ? 'rgba(34, 197, 94, 0.1)' : 'rgba(255, 255, 255, 0.05)',
          border: `1px solid ${isStreaming ? 'var(--accent-green)' : 'var(--glass-border)'}`,
          transition: 'all 0.3s ease'
        }}>
          {isStreaming ? (
            <>
              <span className="pulse-dot" style={{ width: '8px', height: '8px', borderRadius: '50%', background: 'var(--accent-green)', boxShadow: '0 0 8px var(--accent-green)', animation: 'pulse 2s infinite' }}></span>
              <Video size={16} className="text-green" style={{ color: 'var(--accent-green)' }} />
              <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--accent-green)' }}>Surveillance ON</span>
            </>
          ) : (
            <>
              <VideoOff size={16} className="text-muted" />
              <span className="text-muted" style={{ fontSize: '0.85rem', fontWeight: 500 }}>Surveillance OFF</span>
            </>
          )}
        </div>
        
        <div 
          className="user-profile" 
          onClick={() => setShowDropdown(!showDropdown)}
          style={{ cursor: 'pointer', position: 'relative' }}
        >
          <div className="avatar">
            {user?.picture ? (
              <img src={user.picture} alt="Profile" style={{ width: '100%', height: '100%', borderRadius: '50%', objectFit: 'cover' }} />
            ) : (
              <User size={20} />
            )}
          </div>
          <div className="user-info">
            <span className="user-name">{user?.name || user?.email || 'User'}</span>
            <span className="user-role">{user?.role === 'org_owner' ? 'Organization Owner' : user?.role || 'User'}</span>
          </div>

          {showDropdown && (
            <div className="profile-dropdown glass-panel" style={{
              position: 'absolute', top: '120%', right: 0, padding: '0.5rem', 
              borderRadius: '12px', minWidth: '180px', zIndex: 100,
              boxShadow: '0 10px 25px rgba(0,0,0,0.5)',
              display: 'flex', flexDirection: 'column', gap: '0.25rem'
            }}>
              <button 
                onClick={() => {
                   setShowDropdown(false);
                   logout();
                }} 
                style={{
                  width: '100%', padding: '0.75rem', background: 'transparent', 
                  border: 'none', color: 'var(--text-primary)', cursor: 'pointer',
                  textAlign: 'left', borderRadius: '8px', transition: 'background 0.2s',
                  display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.9rem', fontWeight: 500
                }}
                onMouseOver={(e) => e.currentTarget.style.background = 'rgba(255,255,255,0.1)'}
                onMouseOut={(e) => e.currentTarget.style.background = 'transparent'}
              >
                <LogOut size={16} />
                Sign Out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};

export default Topbar;
