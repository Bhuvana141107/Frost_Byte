import { motion } from 'framer-motion';
import {
  AlertCircle,
  ArrowRight,
  Eye,
  EyeOff,
  FlaskConical,
  Lock,
  Mail,
  ShieldCheck,
} from 'lucide-react';
import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BrandLogo } from '../components/common/BrandLogo';
import { useAuth } from '../hooks/useAuth';

export function LoginPage() {
  const { login, demoLogin, loading, error, clearError, cognitoConfigured } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();
    setLocalError(null);

    if (!email.includes('@')) {
      setLocalError('Please enter a valid email address.');
      return;
    }
    if (password.length < 6) {
      setLocalError('Password must be at least 6 characters.');
      return;
    }

    try {
      await login(email, password);
      navigate('/dashboard');
    } catch {
      // handled by useAuth error
    }
  };

  const handleDemoAccess = async () => {
    await demoLogin();
    navigate('/dashboard');
  };

  const displayError = localError || error;

  return (
    <div className="min-h-screen bg-[#F7FAFC] atmospheric-grid flex flex-col justify-center items-center p-4 sm:p-6">
      <div className="w-full max-w-md space-y-6">
        <div className="flex justify-center">
          <BrandLogo to="/" />
        </div>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-panel-glow rounded-3xl p-6 sm:p-8 space-y-6"
        >
          <div className="space-y-1.5 text-center">
            <h1 className="text-2xl font-bold text-[#183448]">Sign In</h1>
            <p className="text-xs text-[#183448]">
              Access your CLEAR AIR WINDOW intelligence dashboard
            </p>
          </div>

          <div
            className={`rounded-xl border px-3.5 py-2.5 text-xs flex items-start gap-2.5 ${
              cognitoConfigured
                ? 'border-[#6EAA91]/35 bg-[#6EAA91]/10 text-[#6EAA91]'
                : 'border-amber-400/35 bg-amber-400/10 text-amber-900'
            }`}
          >
            {cognitoConfigured ? (
              <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5" />
            ) : (
              <FlaskConical className="h-4 w-4 shrink-0 mt-0.5 text-amber-700" />
            )}
            <div>
              {cognitoConfigured ? (
                <span>Amazon Cognito User Pool is configured for authentication.</span>
              ) : (
                <span>
                  <strong>Amazon Cognito Not Configured:</strong> Use Demo Access below to explore
                  the application without claiming live Cognito authentication.
                </span>
              )}
            </div>
          </div>

          {displayError && (
            <div className="rounded-xl border border-[#EB5757]/40 bg-[#EB5757]/10 px-3.5 py-2.5 text-xs text-[#EB5757] flex items-start gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{displayError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="login-email" className="block text-xs font-medium text-[#183448]">
                Email Address
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#718493]" />
                <input
                  id="login-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="evaluator@example.com"
                  required
                  className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] pl-10 pr-3.5 py-2.5 text-sm text-[#183448] placeholder:text-[#718493] focus:border-[#397FA8] focus:outline-none"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label htmlFor="login-password" className="block text-xs font-medium text-[#183448]">
                  Password
                </label>
                <Link
                  to="/forgot-password"
                  className="text-xs text-[#183448] hover:underline"
                >
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#718493]" />
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  required
                  className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] pl-10 pr-10 py-2.5 text-sm text-[#183448] placeholder:text-[#718493] focus:border-[#397FA8] focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[#718493] hover:text-[#183448]"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] py-2.5 text-sm font-semibold text-white hover:brightness-110 disabled:opacity-60 transition"
            >
              {loading ? 'Signing in...' : 'Sign In'}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <div className="relative flex items-center py-1">
            <div className="flex-grow border-t border-[#E3EBF0]" />
            <span className="mx-3 text-[11px] uppercase tracking-wider text-[#718493]">or</span>
            <div className="flex-grow border-t border-[#E3EBF0]" />
          </div>

          <button
            type="button"
            onClick={handleDemoAccess}
            disabled={loading}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-amber-400/40 bg-amber-400/10 py-2.5 text-xs font-semibold text-amber-900 hover:bg-amber-400/15 transition"
          >
            <FlaskConical className="h-4 w-4 text-amber-700" />
            Continue with Demo Access (Sample Data)
          </button>

          <p className="text-center text-xs text-[#718493]">
            Don&apos;t have an account?{' '}
            <Link to="/register" className="text-[#183448] font-medium hover:underline">
              Create Account
            </Link>
          </p>
        </motion.div>
      </div>
    </div>
  );
}
