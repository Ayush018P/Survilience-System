import React, { createContext, useContext, useState, useEffect } from 'react';
import apiClient from '../api/client';
import toast from 'react-hot-toast';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const decodeJwt = (token) => {
    try {
      const base64Url = token.split('.')[1];
      const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
      const jsonPayload = decodeURIComponent(atob(base64).split('').map(function(c) {
          return '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2);
      }).join(''));
      return JSON.parse(jsonPayload);
    } catch (e) {
      return null;
    }
  };

  useEffect(() => {
    // Check if token exists on mount
    const token = localStorage.getItem('token');
    if (token) {
      const decoded = decodeJwt(token);
      if (decoded) {
        setIsAuthenticated(true);
        setUser({ 
          name: decoded.name || 'User', 
          email: decoded.sub, 
          picture: decoded.picture, 
          role: decoded.role || 'user' 
        });
      } else {
        localStorage.removeItem('token');
        setIsAuthenticated(false);
      }
    }
    setLoading(false);
  }, []);

  const handleTokenResponse = (response) => {
    const { access_token, role, name, email, picture } = response.data;
    localStorage.setItem('token', access_token);
    localStorage.setItem('user', JSON.stringify({ name, email, picture, role }));
    setIsAuthenticated(true);
    setUser({ name, email, picture, role });
    return true;
  };

  const loginWithGoogle = async (credential) => {
    try {
      const response = await apiClient.post('/login/google', { credential });
      handleTokenResponse(response);
      toast.success('Logged in successfully');
      return true;
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Login failed');
      return false;
    }
  };

  const loginWithEmail = async (email, password) => {
    try {
      const response = await apiClient.post('/login', { email, password });
      handleTokenResponse(response);
      toast.success('Logged in successfully');
      return true;
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Login failed');
      return false;
    }
  };

  const registerWithEmail = async (name, email, password) => {
    try {
      const response = await apiClient.post('/register', { name, email, password });
      handleTokenResponse(response);
      toast.success('Registered successfully');
      return true;
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Registration failed');
      return false;
    }
  };

  const logout = async () => {
    try {
      await apiClient.post('/logout');
    } catch (error) {
      console.error('Logout error:', error);
    } finally {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      setIsAuthenticated(false);
      setUser(null);
      toast.success('Logged out');
    }
  };

  return (
    <AuthContext.Provider value={{ isAuthenticated, user, loading, loginWithGoogle, loginWithEmail, registerWithEmail, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
