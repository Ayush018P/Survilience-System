import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { GoogleLogin } from '@react-oauth/google';
import toast from 'react-hot-toast';
import './LoginPage.css';

const LoginPage = () => {
  const { loginWithGoogle, loginWithEmail, registerWithEmail } = useAuth();
  const navigate = useNavigate();
  const [isRegistering, setIsRegistering] = useState(false);
  const [formData, setFormData] = useState({ name: '', email: '', password: '' });

  const handleGoogleSuccess = async (credentialResponse) => {
    const success = await loginWithGoogle(credentialResponse.credential);
    if (success) {
      navigate('/dashboard');
    }
  };

  const handleGoogleError = () => {
    toast.error('Google Sign In was unsuccessful. Try again later.');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    let success = false;
    
    if (isRegistering) {
      if (!formData.name) return toast.error('Name is required');
      success = await registerWithEmail(formData.name, formData.email, formData.password);
    } else {
      success = await loginWithEmail(formData.email, formData.password);
    }
    
    if (success) {
      navigate('/dashboard');
    }
  };

  return (
    <div className="login-container">
      <div className="login-card glass-card">
        <div className="login-header">
          <div className="logo-icon-large"></div>
          <h2>NeuroGuard <span>AI</span></h2>
          <p>Privacy-First Offline Surveillance</p>
        </div>
        
        <form onSubmit={handleSubmit} className="login-form">
          {isRegistering && (
            <div className="form-group">
              <input 
                type="text" 
                placeholder="Full Name" 
                className="glass-input" 
                value={formData.name}
                onChange={e => setFormData({...formData, name: e.target.value})}
                required
              />
            </div>
          )}
          <div className="form-group">
            <input 
              type="email" 
              placeholder="Email Address" 
              className="glass-input" 
              value={formData.email}
              onChange={e => setFormData({...formData, email: e.target.value})}
              required
            />
          </div>
          <div className="form-group">
            <input 
              type="password" 
              placeholder="Password" 
              className="glass-input" 
              value={formData.password}
              onChange={e => setFormData({...formData, password: e.target.value})}
              required
            />
          </div>
          <button type="submit" className="btn-primary w-100" style={{ marginTop: '1rem' }}>
            {isRegistering ? 'Create Account' : 'Sign In'}
          </button>
        </form>
        
        <div className="divider">
          <span>OR</span>
        </div>
        
        <div className="flex-center" style={{ margin: '1rem 0' }}>
          <GoogleLogin
            onSuccess={handleGoogleSuccess}
            onError={handleGoogleError}
            theme="filled_black"
            shape="rectangular"
            size="large"
            text={isRegistering ? "signup_with" : "signin_with"}
          />
        </div>
        
        <div className="login-footer">
          <p>
            {isRegistering ? "Already have an account? " : "Don't have an account? "}
            <span style={{color: 'var(--accent-blue)', cursor: 'pointer'}} onClick={() => setIsRegistering(!isRegistering)}>
              {isRegistering ? 'Sign In' : 'Register Here'}
            </span>
          </p>
        </div>
      </div>
    </div>
  );
};

export default LoginPage;
