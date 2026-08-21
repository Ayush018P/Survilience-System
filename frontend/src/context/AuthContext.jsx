import React, { createContext, useContext, useState, useEffect } from 'react';
import apiClient from '../api/client';
import toast from 'react-hot-toast';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Check if token exists on mount
    const token = localStorage.getItem('token');
    if (token) {
      const storedUser = localStorage.getItem('user');
      setIsAuthenticated(true);
      if (storedUser) {
        setUser(JSON.parse(storedUser));
      } else {
        setUser({ name: 'Admin', role: 'admin' });
      }
    }
    setLoading(false);
  }, []);

  const loginWithGoogle = async (credential) => {
    try {
      const response = await apiClient.post('/login/google', { credential });
      const { access_token, role, name, email, picture } = response.data;
      
      localStorage.setItem('token', access_token);
      localStorage.setItem('user', JSON.stringify({ name, email, picture, role }));
      setIsAuthenticated(true);
      setUser({ name, email, picture, role });
      
      toast.success('Logged in successfully');
      return true;
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Login failed');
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
    <AuthContext.Provider value={{ isAuthenticated, user, loading, loginWithGoogle, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
