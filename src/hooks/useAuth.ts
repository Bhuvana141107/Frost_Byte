import { useCallback, useState } from 'react';
import {
  enterDemoAccess,
  getAuthStatus,
  getStoredUser,
  registerAccount,
  signInWithEmail,
  signOutUser,
} from '../services/authService';
import type { AuthUser } from '../types/user';

export function useAuth() {
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const status = getAuthStatus();

  const login = useCallback(async (email: string, password: string) => {
    setLoading(true);
    setError(null);
    try {
      const loggedIn = await signInWithEmail(email, password);
      setUser(loggedIn);
      return loggedIn;
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Sign-in failed.';
      setError(msg);
      throw err;
    } finally {
      setLoading(false);
    }
  }, []);

  const demoLogin = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const demoUser = await enterDemoAccess();
      setUser(demoUser);
      return demoUser;
    } finally {
      setLoading(false);
    }
  }, []);

  const register = useCallback(async (name: string, email: string, password: string) => {
    setLoading(true);
    setError(null);
    try {
      const created = await registerAccount(name, email, password);
      setUser(created);
      return created;
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Registration failed.';
      setError(msg);
      throw err;
    } finally {
      setLoading(false);
    }
  }, []);

  const logout = useCallback(() => {
    signOutUser();
    setUser(null);
  }, []);

  return {
    user,
    loading,
    error,
    clearError: () => setError(null),
    cognitoConfigured: status.cognitoConfigured,
    login,
    demoLogin,
    register,
    logout,
  };
}
