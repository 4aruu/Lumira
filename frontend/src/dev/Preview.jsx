import React, { useState } from 'react';
import Dashboard from '../components/Dashboard';

// Development only (never in a production build): screens that normally need a login or a
// scanned QR, filled with sample data, so they can be checked at every screen size.
// /?preview=dashboard   /?preview=dashboard&empty
const SAMPLE_FILES = [
    { name: 'GUARD.pdf', size: '1.2 MB', status: 'Active', qr_state: 'active', index: 'ready' },
    { name: 'Smart_Irrigation_System_for_Semi_Arid_Farms_dataset.pdf', size: '3.4 MB', status: 'Active', qr_state: 'inactive', index: 'building' },
    { name: 'Solar-Tracker.pdf', size: '0.8 MB', status: 'Active', qr_state: 'destroyed', index: 'ready' },
    { name: 'scanned-poster.pdf', size: '5.1 MB', status: 'Active', qr_state: 'inactive', index: 'failed', index_error: 'it has no text layer' },
];

const SAMPLE_ANALYTICS = {
    total_visitors: 148,
    total_messages: 412,
    avg_session_duration_sec: 160,
    avg_messages_per_session: 2.8,
    peak_hours: [0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 9, 18, 26, 31, 22, 27, 35, 20, 12, 6, 2, 0, 0, 0],
    projects: {
        'GUARD.pdf': { visitors: 96, messages: 280 },
        'Smart_Irrigation_System_for_Semi_Arid_Farms_dataset.pdf': { visitors: 1, messages: 1 },
    },
};

const say = (what) => (...args) => console.info(`[preview] ${what}`, ...args);

function DashboardPreview() {
    const empty = new URLSearchParams(window.location.search).has('empty');
    const [files, setFiles] = useState(empty ? [] : SAMPLE_FILES);
    const [showQrFor, setShowQrFor] = useState(null);
    const setState = (name, qr_state) => setFiles((all) => all.map((f) => (f.name === name ? { ...f, qr_state } : f)));
    return (
        <Dashboard
            files={files}
            analyticsData={empty ? null : SAMPLE_ANALYTICS}
            onNavigate={say('navigate')}
            onDeleteFile={(name) => setFiles((all) => all.filter((f) => f.name !== name))}
            onFileSelect={(e) => say('upload')(e.target.files?.[0]?.name)}
            onOpenChat={say('try as a visitor')}
            onShowQr={setShowQrFor}
            showQrFor={showQrFor}
            onCloseQr={() => setShowQrFor(null)}
            onRefreshAnalytics={say('refresh')}
            onClearAnalytics={say('clear stats')}
            onConvertFile={say('converted')}
            onToggleQr={(name) => setState(name, files.find((f) => f.name === name)?.qr_state === 'active' ? 'inactive' : 'active')}
            onDestroyQr={(name) => setState(name, 'destroyed')}
            onRegenerateQr={(name) => setState(name, 'inactive')}
            onLogout={say('log out')}
            onToast={say('toast')}
        />
    );
}

export default function Preview({ screen }) {
    return <div className="pc-app">{screen === 'dashboard' ? <DashboardPreview /> : <p>Unknown preview: {screen}</p>}</div>;
}
