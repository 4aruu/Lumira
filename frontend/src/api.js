// Single place for backend calls: adds the visitor session header and, for exhibitor
// calls, the bearer token. See specs/001-security-hardening/contracts/http-api.md.
import { API_BASE_URL } from './config';

const TOKEN_KEY = 'lumira_token';

let sessionId = null;
let authExpiredHandler = null;

// --- Exhibitor token (lives only as long as the browser tab) ---
export function setToken(token) {
    sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
    sessionStorage.removeItem(TOKEN_KEY);
}

export function hasToken() {
    return Boolean(sessionStorage.getItem(TOKEN_KEY));
}

export function onAuthExpired(handler) {
    authExpiredHandler = handler;
}

// --- Visitor session id, shared by analytics, chat, stt and speak ---
export function getSessionId() {
    return sessionId;
}

export function newSessionId() {
    sessionId = `s_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    return sessionId;
}

export async function apiFetch(path, { auth = false, headers = {}, ...init } = {}) {
    const merged = { ...headers };
    if (sessionId) merged['X-Session-ID'] = sessionId;
    if (auth) {
        const token = sessionStorage.getItem(TOKEN_KEY);
        if (token) merged['Authorization'] = `Bearer ${token}`;
    }

    const response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers: merged });

    if (auth && response.status === 401) {
        clearToken();
        if (authExpiredHandler) authExpiredHandler();
    }
    return response;
}
