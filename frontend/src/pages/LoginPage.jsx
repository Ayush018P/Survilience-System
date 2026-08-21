import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { GoogleLogin } from '@react-oauth/google';
import toast from 'react-hot-toast';
import './LoginPage.css';

const LoginPage = () => {
  const { loginWithGoogle } = useAuth();
  const navigate = useNavigate();

  const handleGoogleSuccess = async (credentialResponse) => {
    const success = await loginWithGoogle(credentialResponse.credential);
    if (success) {
      navigate('/dashboard');
    }
  };

  const handleGoogleError = () => {
    toast.error('Google Sign In was unsuccessful. Try again later.');
  };

  return (
    <div className="login-container">
      <div className="login-card glass-card">
        <div className="login-header">
          <div className="logo-icon-large"></div>
          <h2>NeuroGuard <span>AI</span></h2>
          <p>Privacy-First Offline Surveillance</p>
        </div>
        
        <div className="login-form flex-center" style={{ margin: '2rem 0' }}>
          <GoogleLogin
            onSuccess={handleGoogleSuccess}
            onError={handleGoogleError}
            theme="filled_black"
            shape="rectangular"
            size="large"
            text="signin_with"
          />
        </div>
        
        <div className="login-footer">
          <p>Secure Admin Access Gateway</p>
        </div>
      </div>
    </div>
  );
};

export default LoginPage;
