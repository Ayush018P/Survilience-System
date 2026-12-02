import React, { createContext, useContext, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import apiClient from '../api/client';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [initialized, setInitialized] = useState(true);

  const checkSession = async () => {
    try {
      const statusRes = await apiClient.get('/auth/setup-status');
      setInitialized(statusRes.data.initialized);

      const token = localStorage.getItem('token');
      if (token && statusRes.data.initialized) {
        const meRes = await apiClient.get('/auth/me');
        setUser(meRes.data);
      } else {
        setUser(null);
      }
    } catch {
      localStorage.removeItem('token');
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    checkSession();
  }, []);

  const login = async (email, password) => {
    try {
      const res = await apiClient.post('/auth/login', { email, password });
      localStorage.setItem('token', res.data.access_token);
      setUser(res.data.user);
      setInitialized(true);
      toast.success(`Signed in as ${res.data.user.name}`);
      return true;
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Authentication failed');
      return false;
    }
  };

  const setupAdmin = async (organizationName, name, email, password) => {
    try {
      const res = await apiClient.post('/auth/setup', {
        organization_name: organizationName,
        name,
        email,
        password,
      });
      localStorage.setItem('token', res.data.access_token);
      setUser(res.data.user);
      setInitialized(true);
      toast.success('Administrator account initialized');
      return true;
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Setup failed');
      return false;
    }
  };

  const logout = () => {
    localStorage.removeItem('token');
    setUser(null);
    toast.success('Signed out');
  };

  return (
    <AuthContext.Provider
      value={{
        isAuthenticated: Boolean(user),
        user,
        loading,
        initialized,
        login,
        setupAdmin,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
