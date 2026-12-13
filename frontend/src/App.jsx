import React, { useState, useEffect, useRef, useCallback } from 'react';
import { apiFetch, clearToken, newSessionId, onAuthExpired } from './api';

// --- Components ---
import MouseGlow from './components/MouseGlow';
import LandingPage from './components/LandingPage';
import ExhibitorLogin from './components/ExhibitorLogin';
import Dashboard from './components/Dashboard';
import ChatView from './components/ChatView';
import DatasetNotFound from './components/DatasetNotFound';
import ThankYou from './components/ThankYou';
import QrUnavailable from './components/QrUnavailable';

// --- Hooks ---
import useAudio, { takeSentences } from './hooks/useAudio';
import { splitReply } from './replyPages';
import useRecorder from './hooks/useRecorder';

export default function App() {
  const [view, setView] = useState('landing');
  const [messages, setMessages] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [isLocked, setIsLocked] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);
  const [authExpiredMessage, setAuthExpiredMessage] = useState('');

  const [files, setFiles] = useState([]);
  const [activeFile, setActiveFile] = useState(null);
  const [showQrFor, setShowQrFor] = useState(null);
  const [errorProject, setErrorProject] = useState(null);
  const [errorReason, setErrorReason] = useState(null);  // 'inactive' | 'destroyed' | null

  // --- Toast Notifications ---
  const [toasts, setToasts] = useState([]);
  const toastIdRef = useRef(0);

  const showToast = useCallback((message, type = 'error') => {
    const id = ++toastIdRef.current;
    setToasts(prev => [...prev, { id, message, type }]);
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 5000);
  }, []);

  // --- Analytics State ---
  const [analyticsData, setAnalyticsData] = useState(null);
  const sessionIdRef = useRef(null);
  const heartbeatRef = useRef(null);
  const visitorProjectRef = useRef(null);

  // --- Abort Controllers ---
  const abortControllerRef = useRef(null);
  const sttControllerRef = useRef(null);

  // --- Visitor screen ---
  const [notice, setNotice] = useState('');       // a short message under the orb
  const [spoken, setSpoken] = useState(null);     // { id, index } of the sentence being read out

  // --- Custom Hooks ---
  const { speakText, stopAudio, unlockAudio, playback, isMuted, setMuted, getVoiceLevel } = useAudio();
  const {
    isListening, startRecording, stopRecording, cancelRecording,
    setOnRecordComplete, setOnRecordError, getMicLevel,
  } = useRecorder();

  // --- Sign-in expiry: any refused exhibitor call returns to login with a message ---
  useEffect(() => {
    onAuthExpired(() => {
      stopEverything();
      setIsAdmin(false);
      setFiles([]);
      setAnalyticsData(null);
      setAuthExpiredMessage('Your session has expired. Please sign in again.');
      setView('exhibitor-login');
    });
    return () => onAuthExpired(null);
  }, []);

  // --- Analytics ---
  const fetchAnalytics = async () => {
    try {
      const res = await apiFetch('/api/analytics', { auth: true });
      if (res.ok) setAnalyticsData(await res.json());
    } catch (e) { console.error('Analytics fetch error:', e); }
    // Also refresh files so per-file stats stay synced
    fetchUploadedFiles();
  };

  const startAnalyticsSession = (project) => {
    const sid = newSessionId();
    sessionIdRef.current = sid;
    visitorProjectRef.current = project;
    apiFetch('/api/analytics/session/start', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sid, project })
    }).catch(() => { });
    if (heartbeatRef.current) clearInterval(heartbeatRef.current);
    heartbeatRef.current = setInterval(sendHeartbeat, 30000);
  };

  // --- Live session end (US6): the heartbeat reports the project's QR state ---
  const endVisitorSession = (state) => {
    stopEverything();
    if (heartbeatRef.current) { clearInterval(heartbeatRef.current); heartbeatRef.current = null; }
    sessionIdRef.current = null;
    setErrorProject(visitorProjectRef.current);
    if (state === 'missing') {
      setErrorReason(null);
      setView('error');
    } else {
      setErrorReason(state);
      setView('qr-unavailable');
    }
  };

  const sendHeartbeat = () => {
    if (!sessionIdRef.current || !visitorProjectRef.current) return;
    apiFetch('/api/analytics/session/heartbeat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: sessionIdRef.current, project: visitorProjectRef.current })
    })
      .then(res => (res.ok ? res.json() : null))  // non-2xx: try again next tick
      .then(data => {
        if (data && data.qr_state && data.qr_state !== 'active') endVisitorSession(data.qr_state);
      })
      .catch(() => { });  // network drop never ends a session on its own
  };

  useEffect(() => () => { if (heartbeatRef.current) clearInterval(heartbeatRef.current); }, []);

  // --- Helpers ---
  /** The project's name, from its file: "GUARDdataset.pdf" is GUARD */
  const cleanProductName = (filename) => {
    const name = (filename || '')
      .replace(/\.pdf$/i, '')
      .replace(/[_-]+/g, ' ')
      .replace(/\s*data\s?set$/i, '')
      .trim();
    return name || 'this project';
  };

  // --- QR Scan Detection (with validation) ---
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const projectParam = params.get('project');

    if (projectParam) {
      // Validate dataset exists AND QR is active before opening chat
      apiFetch(`/api/files/${encodeURIComponent(projectParam)}/exists`)
        .then(res => res.json())
        .then(data => {
          if (data.exists && data.qr_state === 'active') {
            setIsLocked(true);
            setActiveFile(projectParam);
            setMessages([]);
            setView('chat');
            startAnalyticsSession(projectParam);
          } else if (data.exists && (data.qr_state === 'inactive' || data.qr_state === 'destroyed')) {
            // QR exists but is inactive or destroyed — show "unavailable" page
            setErrorProject(projectParam);
            setErrorReason(data.qr_state);
            setView('qr-unavailable');
          } else {
            // Dataset file doesn't exist — show "not found" page
            setErrorProject(projectParam);
            setView('error');
          }
        })
        .catch(() => {
          // Server unreachable
          setErrorProject(projectParam);
          setView('error');
        });
    }
  }, []);

  // --- Stop All ---
  const stopEverything = () => {
    if (abortControllerRef.current) { abortControllerRef.current.abort(); abortControllerRef.current = null; }
    if (sttControllerRef.current) { sttControllerRef.current.abort(); sttControllerRef.current = null; }
    stopAudio();
    setIsLoading(false);
    setIsTranscribing(false);
    setSpoken(null);
  };

  // --- File Management ---
  const fetchUploadedFiles = async () => {
    try {
      const response = await apiFetch('/api/files', { auth: true });
      if (response.ok) {
        const data = await response.json();
        setFiles(data.files || []);
      }
    } catch (error) { console.error("Network Error:", error); }
  };

  // A new PDF is indexed in the background: look again until none is still building.
  const stillBuilding = isAdmin && files.some(f => f.index === 'building');
  useEffect(() => {
    if (!stillBuilding) return;
    const timer = setTimeout(fetchUploadedFiles, 3000);
    return () => clearTimeout(timer);
  }, [stillBuilding, files]);

  const handleDeleteFile = async (filename) => {
    if (!confirm(`Delete "${filename}"? This will invalidate any QR codes for this dataset.`)) return;
    try {
      const res = await apiFetch(`/api/files/${encodeURIComponent(filename)}`, { auth: true, method: 'DELETE' });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Unknown error' }));
        alert(`Failed to delete: ${err.detail || res.statusText}`);
        return;
      }
      // Only remove from UI after backend confirms
      setFiles(prev => prev.filter(f => f.name !== filename));
    } catch (error) {
      alert('Network error. Could not delete file.');
      fetchUploadedFiles();
    }
  };

  const handleFileSelect = async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    if (file.type !== 'application/pdf') return alert("Only PDF files are allowed.");

    // Check for duplicates on the client side first
    if (files.some(f => f.name === file.name)) {
      if (!confirm(`"${file.name}" already exists. Do you want to delete the old one and re-upload?`)) return;
      // Delete old file first
      try {
        await apiFetch(`/api/files/${encodeURIComponent(file.name)}`, { auth: true, method: 'DELETE' });
      } catch { /* proceed anyway, server will reject if still exists */ }
    }

    // Check file size client-side (50MB)
    if (file.size > 50 * 1024 * 1024) {
      return alert(`File too large (${(file.size / (1024 * 1024)).toFixed(1)} MB). Maximum is 50 MB.`);
    }

    const formData = new FormData();
    formData.append("file", file);

    const newFileEntry = { name: file.name, size: "Uploading...", status: "INIT_HANDSHAKE..." };
    setFiles(prev => [newFileEntry, ...prev]);

    try {
      setTimeout(() => setFiles(prev => prev.map(f => f.name === file.name ? { ...f, status: "ENCRYPTING..." } : f)), 800);
      const response = await apiFetch('/api/upload', { auth: true, method: 'POST', body: formData });
      if (!response.ok) {
        const err = await response.json().catch(() => ({ detail: 'Upload failed' }));
        throw new Error(err.detail || `Upload failed (${response.status})`);
      }
      setFiles(prev => prev.map(f => f.name === file.name ? { ...f, status: "Active" } : f));
      fetchUploadedFiles();
      alert(`Success! Lumira is learning from "${file.name}".`);
    } catch (error) {
      alert(error.message || "Upload failed.");
      setFiles(prev => prev.filter(f => f.name !== file.name));
    }
  };

  // --- Voice Upload ---
  const handleVoiceUpload = async (audioBlob, ext = 'webm') => {
    // --- Accidental tap: blob is null when recording was too short ---
    if (!audioBlob) {
      setNotice("I didn't catch that. Keep holding while you talk.");
      return;
    }

    stopEverything();
    setIsTranscribing(true);
    // Unlock AudioContext so the TTS response can play back
    unlockAudio();
    const controller = new AbortController();
    sttControllerRef.current = controller;
    let timedOut = false;
    const timeout = setTimeout(() => { timedOut = true; controller.abort(); }, 60000);
    try {
      const formData = new FormData();
      formData.append("file", audioBlob, `recording.${ext}`);
      const res = await apiFetch('/api/stt', {
        auth: isAdmin,
        method: "POST",
        body: formData,
        signal: controller.signal
      });
      if (res.status === 429) {
        setNotice("You're asking quickly. Give me a few seconds and try again.");
        return;
      }
      if (!res.ok) {
        const errorText = await res.text();
        console.error(`STT failed (${res.status}):`, errorText);
        throw new Error(`STT failed: ${res.status}`);
      }
      const data = await res.json();
      if (data.text?.trim()) {
        if (!controller.signal.aborted) sendMessageToBackend(data.text);
      } else {
        setNotice("I didn't catch that. Try again, a little closer.");
      }
    } catch (e) {
      if (e.name === 'AbortError' && !timedOut) return; // the visitor pressed Stop
      console.error("STT Error:", e);
      setNotice(timedOut
        ? 'That took too long. Try a shorter question.'
        : "I couldn't hear that properly. Check the connection and try again.");
    } finally {
      clearTimeout(timeout);
      if (sttControllerRef.current === controller) sttControllerRef.current = null;
      setIsTranscribing(false);
    }
  };

  // Wire up recorder callback — runs every render to keep ref fresh
  useEffect(() => {
    setOnRecordComplete(handleVoiceUpload);
    setOnRecordError((err) => setNotice(err?.name === 'NotAllowedError'
      ? "The microphone is blocked. Allow it in your browser's settings, or type instead."
      : "I can't use the microphone here. You can type instead."));
  });

  // --- Chat Logic ---
  const sendMessageToBackend = async (textToSend) => {
    if (!textToSend || !textToSend.trim()) return;
    stopEverything();

    const userMsgId = Date.now();
    const aiMsgId = userMsgId + 10;

    setMessages(prev => [...prev, { id: userMsgId, type: 'user', text: textToSend }]);
    setIsLoading(true);
    setNotice('');

    const controller = new AbortController();
    abortControllerRef.current = controller;
    const signal = controller.signal;
    let sentenceCount = 0;
    const say = (sentence) => {
      const index = sentenceCount++;
      speakText(sentence, () => setSpoken({ id: aiMsgId, index }));
    };

    try {
      setMessages(prev => [...prev, { id: aiMsgId, type: 'ai', text: '' }]);

      const response = await apiFetch('/api/chat', {
        auth: isAdmin,
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: textToSend,
          active_file: activeFile,
          session_id: sessionIdRef.current || null,
        }),
        signal: signal
      });

      // --- Fair-use limit: answer kindly and say it out loud ---
      if (response.status === 429) {
        const slowDown = "You're asking quickly. Give me a few seconds and try again.";
        setMessages(prev => prev.map(msg => msg.id === aiMsgId ? { ...msg, text: slowDown } : msg));
        say(slowDown);
        return;
      }

      // --- Handle dataset-deleted-mid-conversation ---
      if (response.status === 404) {
        setMessages(prev => prev.map(msg => msg.id === aiMsgId
          ? { ...msg, text: 'This project has been removed. You can scan the QR code at another one.' }
          : msg
        ));
        return;
      }

      // --- Handle QR deactivated ---
      if (response.status === 403) {
        setMessages(prev => prev.map(msg => msg.id === aiMsgId
          ? { ...msg, text: 'This project is switched off at the moment. You can scan the QR code at another one.' }
          : msg
        ));
        return;
      }

      if (!response.ok) {
        const err = await response.json().catch(() => ({ detail: 'Server error' }));
        // Remove blank AI placeholder, show toast instead
        setMessages(prev => prev.filter(msg => msg.id !== aiMsgId));
        setNotice(typeof err.detail === 'string' ? err.detail : 'Something went wrong. Please try again.');
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let aiText = '';
      let sentenceBuffer = '';
      let heard = 0; // how much of the shown reply has gone to the voice
      // The pages line is shown under the answer and never spoken (contracts/http.md).
      const show = (done) => {
        const { shown, source } = splitReply(aiText, done);
        sentenceBuffer += shown.slice(heard);
        heard = Math.max(heard, shown.length);
        setMessages(prev => prev.map(msg => msg.id === aiMsgId
          ? { ...msg, text: shown, pages: source?.pages, sourceProject: source?.project }
          : msg));
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });

        // --- Intercept ERROR_NOTIFICATION tokens from backend ---
        if (chunk.includes('ERROR_NOTIFICATION:')) {
          const errorMsg = chunk.replace('ERROR_NOTIFICATION:', '').trim();
          // Remove the blank AI placeholder bubble
          setMessages(prev => prev.filter(msg => msg.id !== aiMsgId));
          setNotice(errorMsg);
          return;
        }

        aiText += chunk;
        show(false);
        // One sentence at a time, so the first is heard while the next is still being made.
        const { sentences, rest } = takeSentences(sentenceBuffer);
        sentences.forEach(say);
        sentenceBuffer = rest;
      }
      show(true);
      if (sentenceBuffer.trim()) say(sentenceBuffer);

    } catch (error) {
      if (error.name !== 'AbortError') {
        setMessages(prev => prev.filter(msg => msg.id !== aiMsgId));
        setNotice('The connection dropped. Please try again.');
      }
    } finally {
      // Unless the visitor has already asked something else.
      if (abortControllerRef.current === controller) {
        setIsLoading(false);
        abortControllerRef.current = null;
      }
    }
  };

  // --- Dashboard Handlers ---
  const handleOpenChat = (filename) => {
    setActiveFile(filename);
    setIsAdmin(true);
    setIsLocked(true);
    setMessages([]);
    setNotice('');
    setView('chat');
  };

  const handleLogout = () => {
    stopEverything();  // Stop audio + abort requests
    clearToken();
    setView('landing');
    setIsAdmin(false);
  };

  const handleLoginSuccess = () => {
    setAuthExpiredMessage('');
    setIsAdmin(true);
    setView('exhibitor-dash');
    fetchAnalytics();  // also refreshes the file list
  };

  const handleClearAnalytics = async () => {
    try {
      const res = await apiFetch('/api/analytics/clear', { auth: true, method: 'DELETE' });
      if (res.ok) {
        const fresh = await res.json();
        setAnalyticsData(fresh);
        showToast('Analytics cleared — slate is clean.', 'success');
      } else {
        showToast('Could not clear analytics. Try again.');
      }
    } catch {
      showToast('Network error while clearing analytics.');
    }
  };

  const handleToggleQr = async (filename) => {
    try {
      const res = await apiFetch(`/api/files/${encodeURIComponent(filename)}/toggle-qr`, { auth: true, method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setFiles(prev => prev.map(f =>
          f.name === filename ? { ...f, qr_active: data.qr_active, qr_state: data.qr_state } : f
        ));
        showToast(`QR for "${filename}" is now ${data.qr_state.toUpperCase()}.`, 'success');
      } else {
        const err = await res.json().catch(() => ({ detail: 'Error' }));
        showToast(err.detail || 'Could not toggle QR status.');
      }
    } catch {
      showToast('Network error while toggling QR.');
    }
  };

  const handleDestroyQr = async (filename) => {
    try {
      const res = await apiFetch(`/api/files/${encodeURIComponent(filename)}/destroy-qr`, { auth: true, method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setFiles(prev => prev.map(f =>
          f.name === filename ? { ...f, qr_active: false, qr_state: 'destroyed' } : f
        ));
        showToast(`QR for "${filename}" has been permanently destroyed.`, 'success');
      } else {
        showToast('Could not destroy QR.');
      }
    } catch {
      showToast('Network error while destroying QR.');
    }
  };

  const handleRegenerateQr = async (filename) => {
    try {
      const res = await apiFetch(`/api/files/${encodeURIComponent(filename)}/regenerate-qr`, { auth: true, method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setFiles(prev => prev.map(f =>
          f.name === filename ? { ...f, qr_active: false, qr_state: 'inactive' } : f
        ));
        showToast(`QR for "${filename}" regenerated! It is now INACTIVE — activate it when ready.`, 'success');
      } else {
        showToast('Could not regenerate QR.');
      }
    } catch {
      showToast('Network error while regenerating QR.');
    }
  };

  const handleStartTalking = () => {
    stopEverything();
    setNotice('');
    startRecording();
  };

  const handleHearAgain = () => {
    const last = messages.findLast(msg => msg.type === 'ai' && msg.text);
    if (!last) return;
    stopEverything();
    const { sentences, rest } = takeSentences(last.text);
    [...sentences, rest].forEach((sentence, index) =>
      speakText(sentence, () => setSpoken({ id: last.id, index })));
  };

  const status = isListening ? 'listening'
    : playback === 'speaking' ? 'speaking'
    : isTranscribing ? 'hearing'
    : isLoading || playback === 'waiting' ? 'thinking'
    : 'idle';

  // --- Phones pause timers in the background: check in as soon as the page is visible ---
  useEffect(() => {
    if (!isLocked || isAdmin) return;
    const onVisible = () => {
      if (document.visibilityState === 'visible' && heartbeatRef.current) sendHeartbeat();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [isLocked, isAdmin]);

  // --- QR Tab Cleanup: clear URL params when visitor leaves ---
  useEffect(() => {
    if (!isLocked || isAdmin) return; // Only for QR-scanned visitor sessions
    const onBeforeUnload = () => {
      // Stop analytics heartbeat
      if (heartbeatRef.current) clearInterval(heartbeatRef.current);
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [isLocked, isAdmin]);

  const handleNavigateBack = () => {
    stopEverything();  // Stop audio + abort requests when leaving chat
    isAdmin ? setView('exhibitor-dash') : setView('landing');
  };

  /** Exit for QR-scanned visitors — clears session and shows a goodbye page */
  const handleExitChat = () => {
    stopEverything();
    setIsLocked(false);
    setActiveFile(null);
    setMessages([]);
    // Clear the ?project= URL param so refreshing doesn't re-enter chat
    window.history.replaceState({}, '', '/');
    setView('goodbye');
  };

  return (
    <div className={`w-full h-screen text-white font-sans selection:bg-violet-500/30 relative bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950 ${view === 'landing' ? 'overflow-y-auto overflow-x-hidden' : 'overflow-hidden'}`}>
      {view !== 'chat' && view !== 'goodbye' && <MouseGlow />}
      <div className="fixed inset-0 z-0 pointer-events-none overflow-hidden">
        <div className="absolute -top-[10%] -left-[10%] w-[50%] h-[50%] rounded-full bg-violet-600/20 blur-[120px] animate-blob" />
        <div className="absolute -bottom-[10%] -right-[10%] w-[50%] h-[50%] rounded-full bg-indigo-600/20 blur-[120px] animate-blob animation-delay-2000" />
      </div>
      {view === 'landing' && <LandingPage onNavigate={setView} />}
      {view === 'goodbye' && <ThankYou />}
      {view === 'qr-unavailable' && (
        <QrUnavailable
          projectName={errorProject}
          reason={errorReason}
        />
      )}
      {view === 'error' && (
        <DatasetNotFound
          projectName={errorProject}
          onGoHome={() => { setErrorProject(null); setView('landing'); window.history.replaceState({}, '', '/'); }}
        />
      )}
      {view === 'exhibitor-login' && (
        <ExhibitorLogin
          onNavigate={setView}
          onLoginSuccess={handleLoginSuccess}
          expiredMessage={authExpiredMessage}
        />
      )}
      {view === 'exhibitor-dash' && (
        <Dashboard
          files={files}
          analyticsData={analyticsData}
          onNavigate={setView}
          onDeleteFile={handleDeleteFile}
          onFileSelect={handleFileSelect}
          onOpenChat={handleOpenChat}
          onShowQr={setShowQrFor}
          showQrFor={showQrFor}
          onCloseQr={() => setShowQrFor(null)}
          onRefreshAnalytics={fetchAnalytics}
          onClearAnalytics={handleClearAnalytics}
          onConvertFile={fetchUploadedFiles}
          onToggleQr={handleToggleQr}
          onDestroyQr={handleDestroyQr}
          onRegenerateQr={handleRegenerateQr}
          onLogout={handleLogout}
        />
      )}
      {view === 'chat' && (
        <ChatView
          messages={messages}
          status={status}
          notice={notice}
          spoken={spoken}
          projectName={cleanProductName(activeFile)}
          activeFile={activeFile}
          isAdmin={isAdmin}
          isMuted={isMuted}
          onAsk={sendMessageToBackend}
          onStartTalking={handleStartTalking}
          onSendTalking={stopRecording}
          onCancelTalking={cancelRecording}
          onStop={stopEverything}
          onHearAgain={handleHearAgain}
          onMute={setMuted}
          onUnlockAudio={unlockAudio}
          onBack={handleNavigateBack}
          onLeave={handleExitChat}
          getLevel={isListening ? getMicLevel : getVoiceLevel}
        />
      )}

      {/* ── Toast Notifications ── */}
      <style>{`
        @keyframes toast-slide-in {
          from { opacity: 0; transform: translateX(100%) scale(0.95); }
          to   { opacity: 1; transform: translateX(0)   scale(1); }
        }
        @keyframes toast-slide-out {
          from { opacity: 1; transform: translateX(0)   scale(1); }
          to   { opacity: 0; transform: translateX(100%) scale(0.95); }
        }
        .lumira-toast {
          animation: toast-slide-in 0.35s cubic-bezier(.22,1,.36,1) both;
          pointer-events: auto;
        }
      `}</style>
      <div style={{
        position: 'fixed', top: '20px', right: '20px', zIndex: 9999,
        display: 'flex', flexDirection: 'column', gap: '10px',
        maxWidth: '340px', pointerEvents: 'none'
      }}>
        {toasts.map(toast => {
          const isSuccess = toast.type === 'success';
          const accentColor = isSuccess ? '16,185,129' : '239,68,68';
          const titleColor = isSuccess ? '#6ee7b7' : '#fca5a5';
          const titleLabel = isSuccess ? 'Done' : 'Error';
          const iconEmoji = isSuccess ? '✓' : '⚡';
          return (
          <div
            key={toast.id}
            className="lumira-toast"
            style={{
              display: 'flex', alignItems: 'flex-start', gap: '12px',
              padding: '14px 16px',
              background: 'linear-gradient(135deg, rgba(30,10,40,0.92), rgba(20,10,35,0.96))',
              backdropFilter: 'blur(20px)',
              borderRadius: '14px',
              border: `1px solid rgba(${accentColor},0.35)`,
              boxShadow: `0 8px 32px rgba(0,0,0,0.5), 0 0 0 1px rgba(${accentColor},0.1), inset 0 1px 0 rgba(255,255,255,0.06)`,
            }}
          >
            {/* Icon */}
            <div style={{
              width: '32px', height: '32px', borderRadius: '10px', flexShrink: 0,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              background: `rgba(${accentColor},0.15)`,
              border: `1px solid rgba(${accentColor},0.3)`,
              fontSize: '16px', fontWeight: 700, color: titleColor
            }}>
              {iconEmoji}
            </div>
            {/* Message */}
            <div style={{ flex: 1, minWidth: 0 }}>
              <p style={{
                margin: 0, fontSize: '0.78rem', fontWeight: 600,
                color: titleColor, letterSpacing: '0.02em', marginBottom: '2px'
              }}>
                {titleLabel}
              </p>
              <p style={{
                margin: 0, fontSize: '0.82rem', lineHeight: 1.5,
                color: 'rgba(203,213,225,0.85)'
              }}>
                {toast.message}
              </p>
            </div>
            {/* Dismiss */}
            <button
              onClick={() => setToasts(prev => prev.filter(t => t.id !== toast.id))}
              style={{
                background: 'none', border: 'none', cursor: 'pointer',
                color: 'rgba(148,163,184,0.6)', fontSize: '18px',
                lineHeight: 1, padding: '2px', flexShrink: 0,
                pointerEvents: 'auto',
                transition: 'color 0.2s'
              }}
              onMouseEnter={e => e.currentTarget.style.color = '#fff'}
              onMouseLeave={e => e.currentTarget.style.color = 'rgba(148,163,184,0.6)'}
            >
              ×
            </button>
          </div>
          );
        })}
      </div>
    </div>
  );
}