import React, { useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import { apiFetch, setToken } from '../api';
import CodeInput from './CodeInput';
import './ExhibitorLogin.css';

const ExhibitorLogin = ({ onNavigate, onLoginSuccess, expiredMessage = '' }) => {
    const [authStep, setAuthStep] = useState('email');
    const [email, setEmail] = useState('');
    const [otp, setOtp] = useState('');
    const [isSendingOtp, setIsSendingOtp] = useState(false);
    const [sessionId, setSessionId] = useState('');
    const [errorMessage, setErrorMessage] = useState('');
    const [infoMessage, setInfoMessage] = useState('');

    const handleSendOtp = async () => {
        setIsSendingOtp(true);
        setErrorMessage('');
        try {
            const res = await apiFetch('/api/auth/otp/generate', {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ email: email.trim() })
            });
            const data = await res.json();
            if (!res.ok) {
                if (res.status === 422) setErrorMessage("Please enter a valid email address.");
                else if (res.status === 429) setErrorMessage("Too many requests. Please wait a few minutes and try again.");
                else setErrorMessage(typeof data.detail === 'string' ? data.detail : "Something went wrong.");
                return;
            }
            setSessionId(data.session_id);
            setInfoMessage(data.message || "If this email is registered, a code was sent.");
            setAuthStep("otp");
        } catch { setErrorMessage("Network error."); }
        finally { setIsSendingOtp(false); }
    };

    const handleVerifyOtp = async () => {
        setErrorMessage('');
        try {
            const res = await apiFetch('/api/auth/otp/verify', {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ session_id: sessionId, otp: otp.trim() })
            });
            if (!res.ok) { setErrorMessage("Invalid or expired code"); return; }
            const data = await res.json();
            setToken(data.access_token);
            onLoginSuccess();
        } catch { setErrorMessage("Network error."); }
    };

    const submit = (e) => {
        e.preventDefault();
        if (authStep === 'email') handleSendOtp();
        else handleVerifyOtp();
    };

    const showExpired = expiredMessage && !errorMessage && authStep === 'email';
    const showInfo = infoMessage && authStep === 'otp' && !errorMessage;

    return (
        <div className="login">
            <aside className="login-side">
                <span className="pc-mark">Lumira</span>
                <div className="login-intro">
                    <p className="pc-cap pc-cap--accent">For exhibitors</p>
                    <h1 className="pc-serif">Set up your <em>stand</em>.</h1>
                    <p className="login-lede pc-serif">
                        Upload your project's PDF, print its QR code, and Lumira answers visitors from it.
                    </p>
                </div>
                <button type="button" className="pc-btn pc-btn--quiet login-back" onClick={() => onNavigate('landing')}>
                    <ArrowLeft size={16} aria-hidden="true" /> Back to home
                </button>
            </aside>

            <main className="login-main">
                <form className="login-form" onSubmit={submit} noValidate>
                    <h2 className="pc-serif">Sign in</h2>

                    {showExpired && <p className="login-note" data-tone="paused" role="status">{expiredMessage}</p>}
                    {showInfo && <p className="login-note" role="status">{infoMessage}</p>}

                    {authStep === 'email' ? (
                        <div className="login-field">
                            <label htmlFor="login-email">Email</label>
                            <input
                                id="login-email"
                                className="login-input"
                                type="email"
                                autoComplete="email"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                placeholder="name@company.com"
                                aria-invalid={errorMessage ? true : undefined}
                                aria-describedby={errorMessage ? 'login-error' : undefined}
                            />
                            {errorMessage && <p id="login-error" className="login-error" role="alert">{errorMessage}</p>}
                        </div>
                    ) : (
                        <div className="login-field">
                            <label htmlFor="login-code">Enter the 6-digit code from your email</label>
                            <CodeInput
                                id="login-code"
                                value={otp}
                                onChange={setOtp}
                                describedBy={errorMessage ? 'login-error' : undefined}
                            />
                            {errorMessage && <p id="login-error" className="login-error" role="alert">{errorMessage}</p>}
                        </div>
                    )}

                    {authStep === 'email' ? (
                        <button type="submit" className="pc-btn pc-btn--primary login-submit" disabled={isSendingOtp}>
                            {isSendingOtp ? 'Sending…' : 'Send me a code'}
                        </button>
                    ) : (
                        <>
                            <button type="submit" className="pc-btn pc-btn--primary login-submit" disabled={otp.length !== 6}>
                                Sign in
                            </button>
                            <button
                                type="button"
                                className="pc-btn pc-btn--quiet"
                                onClick={() => { setAuthStep('email'); setOtp(''); setErrorMessage(''); }}
                            >
                                Use a different email
                            </button>
                        </>
                    )}
                </form>
            </main>
        </div>
    );
};

export default ExhibitorLogin;
