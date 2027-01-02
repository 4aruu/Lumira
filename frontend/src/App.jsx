import React, { useState, useEffect, useRef, useCallback } from 'react';
import { apiFetch, clearToken, newSessionId, onAuthExpired } from './api';

// --- Components ---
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
import { projectTitle } from './placard';
import * as msg from './messages';
import Toasts from './components/Toasts';
import { takeFile, uploadProblem, withPlaceholder } from './upload';

// The server's own explanation of a failed request, when it has one worth showing.
const serverDetail = (res) => res.json().then((body) => msg.sentence(body?.detail), () => undefined);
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
  const dismissToast = useCallback((id) => setToasts(prev => prev.filter(t => t.id !== id)), []);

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
    // Register once. stopEverything only uses refs, setters and the stable stopAudio, so the
    // first render's copy stays correct; listing it would re-register on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
    // Once per page load. startAnalyticsSession only uses refs and setters; listing it would
    // re-check the project and restart the session on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
    if (!confirm(msg.confirmDelete(filename))) return;
    const action = `delete ${projectTitle(filename)}`;
    try {
      const res = await apiFetch(`/api/files/${encodeURIComponent(filename)}`, { auth: true, method: 'DELETE' });
      if (!res.ok) {
        showToast(msg.failed(action, await serverDetail(res)));
        return;
      }
      // Only remove from UI after backend confirms
      setFiles(prev => prev.filter(f => f.name !== filename));
    } catch {
      showToast(msg.failed(action));
      fetchUploadedFiles();
    }
  };

  const handleFileSelect = async (event) => {
    const file = takeFile(event);  // also clears the picker, so the same file can be chosen again
    if (!file) return;
    // Every check runs before anything is deleted, so a file Lumira would refuse never costs
    // the exhibitor the project it was meant to replace.
    const problem = uploadProblem(file);
    if (problem) return showToast(problem);

    if (files.some(f => f.name === file.name)) {
      if (!confirm(msg.confirmReplace(file.name))) return;
      const action = `replace ${projectTitle(file.name)}`;
      try {
        const res = await apiFetch(`/api/files/${encodeURIComponent(file.name)}`, { auth: true, method: 'DELETE' });
        if (!res.ok) return showToast(msg.failed(action, await serverDetail(res)));
      } catch {
        return showToast(msg.failed(action));
      }
    }

    const formData = new FormData();
    formData.append("file", file);
    setFiles(prev => withPlaceholder(prev, file.name));

    let detail;
    try {
      const response = await apiFetch('/api/upload', { auth: true, method: 'POST', body: formData });
      if (!response.ok) {
        detail = await serverDetail(response);
        throw new Error(`upload failed with status ${response.status}`);
      }
      setFiles(prev => prev.map(f => f.name === file.name ? { ...f, status: "Active" } : f));
      fetchUploadedFiles();
      showToast(msg.uploaded(file.name), 'success');
    } catch (error) {
      console.warn('upload failed', error);
      showToast(msg.failed(`upload ${projectTitle(file.name)}`, detail));
      fetchUploadedFiles();  // show what the server really has, not a guess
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
        showToast(msg.statsCleared(), 'success');
      } else {
        showToast(msg.failed('clear the stats', await serverDetail(res)));
      }
    } catch {
      showToast(msg.failed('clear the stats'));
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
        showToast(data.qr_state === 'active' ? msg.qrOn(filename) : msg.qrPaused(filename), 'success');
      } else {
        showToast(msg.failed(`change the QR for ${projectTitle(filename)}`, await serverDetail(res)));
      }
    } catch {
      showToast(msg.failed(`change the QR for ${projectTitle(filename)}`));
    }
  };

  const handleDestroyQr = async (filename) => {
    try {
      const res = await apiFetch(`/api/files/${encodeURIComponent(filename)}/destroy-qr`, { auth: true, method: 'POST' });
      if (res.ok) {
        setFiles(prev => prev.map(f =>
          f.name === filename ? { ...f, qr_active: false, qr_state: 'destroyed' } : f
        ));
        showToast(msg.qrRetired(filename), 'success');
      } else {
        showToast(msg.failed(`retire the QR for ${projectTitle(filename)}`, await serverDetail(res)));
      }
    } catch {
      showToast(msg.failed(`retire the QR for ${projectTitle(filename)}`));
    }
  };

  const handleRegenerateQr = async (filename) => {
    try {
      const res = await apiFetch(`/api/files/${encodeURIComponent(filename)}/regenerate-qr`, { auth: true, method: 'POST' });
      if (res.ok) {
        setFiles(prev => prev.map(f =>
          f.name === filename ? { ...f, qr_active: false, qr_state: 'inactive' } : f
        ));
        showToast(msg.qrRestored(filename), 'success');
      } else {
        showToast(msg.failed(`bring back the QR for ${projectTitle(filename)}`, await serverDetail(res)));
      }
    } catch {
      showToast(msg.failed(`bring back the QR for ${projectTitle(filename)}`));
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
    // sendHeartbeat reads only refs, so an older copy behaves the same; listing it would
    // swap the listener on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
    <div className="pc-app">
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
          onToast={showToast}
        />
      )}
      {view === 'chat' && (
        <ChatView
          messages={messages}
          status={status}
          notice={notice}
          spoken={spoken}
          projectName={projectTitle(activeFile)}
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

      <Toasts toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}