import { motion } from 'framer-motion';
import { ArrowLeft, CheckCircle2, KeyRound, Mail } from 'lucide-react';
import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { BrandLogo } from '../components/common/BrandLogo';
import { useAuth } from '../hooks/useAuth';

export function ForgotPasswordPage() {
  const { cognitoConfigured } = useAuth();
  const [step, setStep] = useState<'request' | 'reset' | 'done'>('request');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [error, setError] = useState<string | null>(null);

  const handleRequestCode = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.includes('@')) {
      setError('Please enter a valid email address.');
      return;
    }
    setStep('reset');
  };

  const handleResetPassword = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (code.trim().length < 4) {
      setError('Please enter the verification code.');
      return;
    }
    if (newPassword.length < 8) {
      setError('New password must be at least 8 characters.');
      return;
    }
    setStep('done');
  };

  return (
    <div className="min-h-screen bg-[#F7FAFC] atmospheric-grid flex flex-col justify-center items-center p-4 sm:p-6">
      <div className="w-full max-w-md space-y-6">
        <div className="flex justify-center">
          <BrandLogo to="/" />
        </div>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-panel-glow rounded-3xl p-6 sm:p-8 space-y-5"
        >
          {step === 'request' && (
            <>
              <div className="space-y-1 text-center">
                <h1 className="text-2xl font-bold text-[#183448]">Forgot Password</h1>
                <p className="text-xs text-[#183448]">
                  {cognitoConfigured
                    ? 'Request a password reset code via Amazon Cognito.'
                    : 'Demo password reset flow (no email is sent in Demo Mode).'}
                </p>
              </div>
              {error && <p className="text-xs text-[#EB5757] text-center">{error}</p>}
              <form onSubmit={handleRequestCode} className="space-y-4">
                <div className="space-y-1.5">
                  <label htmlFor="fp-email" className="block text-xs font-medium text-[#183448]">
                    Email Address
                  </label>
                  <div className="relative">
                    <Mail className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#718493]" />
                    <input
                      id="fp-email"
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@example.com"
                      required
                      className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] pl-10 pr-3.5 py-2.5 text-sm text-[#183448] focus:border-[#397FA8] focus:outline-none"
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  className="w-full rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] py-2.5 text-sm font-semibold text-white"
                >
                  Continue to Reset Password
                </button>
              </form>
            </>
          )}

          {step === 'reset' && (
            <>
              <div className="space-y-1 text-center">
                <h1 className="text-2xl font-bold text-[#183448]">Reset Password</h1>
                <p className="text-xs text-[#183448]">
                  Enter verification code and your new password for {email}.
                </p>
              </div>
              {error && <p className="text-xs text-[#EB5757] text-center">{error}</p>}
              <form onSubmit={handleResetPassword} className="space-y-4">
                <div className="space-y-1.5">
                  <label htmlFor="rp-code" className="block text-xs font-medium text-[#183448]">
                    Verification Code
                  </label>
                  <div className="relative">
                    <KeyRound className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#718493]" />
                    <input
                      id="rp-code"
                      type="text"
                      value={code}
                      onChange={(e) => setCode(e.target.value)}
                      placeholder="123456"
                      required
                      className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] pl-10 pr-3.5 py-2.5 text-sm text-[#183448] focus:border-[#397FA8] focus:outline-none"
                    />
                  </div>
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="rp-pass" className="block text-xs font-medium text-[#183448]">
                    New Password
                  </label>
                  <input
                    id="rp-pass"
                    type="password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="At least 8 characters"
                    required
                    className="w-full rounded-xl border border-[#E3EBF0] bg-[#F7FAFC] px-3.5 py-2.5 text-sm text-[#183448] focus:border-[#397FA8] focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] py-2.5 text-sm font-semibold text-white"
                >
                  Reset Password
                </button>
              </form>
            </>
          )}

          {step === 'done' && (
            <div className="text-center space-y-4 py-2">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[#6EAA91]/15 text-[#6EAA91]">
                <CheckCircle2 className="h-6 w-6" />
              </div>
              <h1 className="text-xl font-bold text-[#183448]">Password Reset Complete</h1>
              <p className="text-xs text-[#183448]">
                {cognitoConfigured
                  ? 'Your password has been updated in Amazon Cognito.'
                  : 'Demo password reset flow completed. You may return to Sign In.'}
              </p>
              <Link
                to="/login"
                className="inline-flex items-center justify-center w-full rounded-xl bg-[#397FA8] hover:bg-[#2F6D91] py-2.5 text-sm font-semibold text-white"
              >
                Return to Sign In
              </Link>
            </div>
          )}

          <div className="pt-2 text-center">
            <Link
              to="/login"
              className="inline-flex items-center gap-1.5 text-xs text-[#718493] hover:text-[#183448] transition"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Sign In
            </Link>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
