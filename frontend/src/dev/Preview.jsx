import React, { useState } from 'react';
import Dashboard from '../components/Dashboard';
import Toasts from '../components/Toasts';
import DatasetNotFound from '../components/DatasetNotFound';
import QrUnavailable from '../components/QrUnavailable';
import * as msg from '../messages';

// Development only (never in a production build): screens that normally need a login or a
// scanned QR, filled with sample data, so they can be checked at every screen size.
// /?preview=dashboard   /?preview=dashboard&empty   /?preview=not-found
// /?preview=unavailable&reason=destroyed   /?preview=unavailable&reason=inactive
const SAMPLE_FILES = [
    { name: 'GUARD.pdf', size: '1.2 MB', status: 'Active', qr_state: 'active', index: 'ready' },
    { name: 'Smart_Irrigation_System_for_Semi_Arid_Farms_dataset.pdf', size: '3.4 MB', status: 'Active', qr_state: 'inactive', index: 'building' },
    { name: 'Solar-Tracker.pdf', size: '0.8 MB', status: 'Active', qr_state: 'destroyed', index: 'ready' },
    { name: 'scanned-poster.pdf', size: '5.1 MB', status: 'Active', qr_state: 'inactive', index: 'failed', index_error: 'it has no text layer' },
];

const SAMPLE_ANALYTICS = {
    total_visitors: 148,
    total_messages: 412,
    total_questions: 206,
    avg_session_duration_sec: 160,
    avg_messages_per_session: 2.8,
    avg_questions_per_session: 1.4,
    peak_hours: [0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 9, 18, 26, 31, 22, 27, 35, 20, 12, 6, 2, 0, 0, 0],
    peak_question_hours: [0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 5, 9, 13, 16, 11, 14, 18, 10, 6, 3, 1, 0, 0, 0],
    projects: {
        'GUARD.pdf': { visitors: 96, messages: 280, questions: 140 },
        'Smart_Irrigation_System_for_Semi_Arid_Farms_dataset.pdf': { visitors: 1, messages: 2, questions: 1 },
    },
};

const say = (what) => (...args) => console.info(`[preview] ${what}`, ...args);

function DashboardPreview() {
    const empty = new URLSearchParams(window.location.search).has('empty');
    const [files, setFiles] = useState(empty ? [] : SAMPLE_FILES);
    const [showQrFor, setShowQrFor] = useState(null);
    const [toasts, setToasts] = useState([]);
    const toast = (message, type = 'error') => setToasts((all) => [...all, { id: Date.now() + Math.random(), message, type }]);
    const setState = (name, qr_state) => setFiles((all) => all.map((f) => (f.name === name ? { ...f, qr_state } : f)));
    return (
        <>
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
            onRefreshAnalytics={() => toast(msg.failed('refresh the stats', 'The preview has no server.'))}
            onClearAnalytics={() => toast(msg.statsCleared(), 'success')}
            onConvertFile={say('converted')}
            onToggleQr={(name) => {
                const on = files.find((f) => f.name === name)?.qr_state !== 'active';
                setState(name, on ? 'active' : 'inactive');
                toast(on ? msg.qrOn(name) : msg.qrPaused(name), 'success');
            }}
            onDestroyQr={(name) => { setState(name, 'destroyed'); toast(msg.qrRetired(name), 'success'); }}
            onRegenerateQr={(name) => { setState(name, 'inactive'); toast(msg.qrRestored(name), 'success'); }}
            onLogout={say('log out')}
            onToast={toast}
        />
        <Toasts toasts={toasts} onDismiss={(id) => setToasts((all) => all.filter((t) => t.id !== id))} />
        </>
    );
}

const LONG_NAME = 'Smart_Irrigation_System_for_Semi_Arid_Farms_dataset.pdf';

function Screen({ screen }) {
    const params = new URLSearchParams(window.location.search);
    if (screen === 'dashboard') return <DashboardPreview />;
    if (screen === 'not-found') return <DatasetNotFound projectName={LONG_NAME} onGoHome={say('go home')} />;
    if (screen === 'unavailable') return <QrUnavailable projectName="GUARD.pdf" reason={params.get('reason')} />;
    return <p>Unknown preview: {screen}</p>;
}

export default function Preview({ screen }) {
    return <div className="pc-app"><Screen screen={screen} /></div>;
}
