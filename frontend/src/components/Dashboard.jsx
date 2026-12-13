import React, { useEffect, useRef, useState } from 'react';
import { FileUp, LogOut, RefreshCw } from 'lucide-react';
import { phonesCannotOpen, visitorLink } from '../visitorLink';
import { apiFetch } from '../api';
import { formatVisit, hasPeak, pickSelected, projectTitle, qrStatus, visitsLine } from '../placard';
import AnimatedQR from './AnimatedQR';
import QrImage from './QrImage';
import './Dashboard.css';

const HOURS = Array.from({ length: 24 }, (_, hour) => hour);
const stacked = () => window.matchMedia?.('(max-width: 959px)').matches ?? false;

const Dashboard = ({
    files, analyticsData,
    onDeleteFile, onFileSelect,
    onOpenChat, onShowQr, showQrFor, onCloseQr,
    onRefreshAnalytics, onClearAnalytics, onConvertFile, onToggleQr, onDestroyQr, onRegenerateQr, onLogout,
    onToast = () => {},
}) => {
    const fileInputRef = useRef(null);
    const convertInputRef = useRef(null);
    const detailRef = useRef(null);
    const [converting, setConverting] = useState(false);
    const [dragging, setDragging] = useState(false);
    const [chosen, setChosen] = useState(null);
    const [visitorUrl, setVisitorUrl] = useState(null); // where phones reach Lumira (PUBLIC_URL)

    useEffect(() => {
        const controller = new AbortController();
        apiFetch('/api/site', { auth: true, signal: controller.signal })
            .then(res => (res.ok ? res.json() : Promise.reject(new Error(`status ${res.status}`))))
            .then(data => setVisitorUrl(data.visitor_url || null))
            .catch(err => {
                if (err.name !== 'AbortError') console.warn('visitor address unavailable; QR codes use this page\'s address', err);
            });
        return () => controller.abort();
    }, []);

    const selectedName = pickSelected(files, chosen);
    const selected = files.find((f) => f.name === selectedName);
    const totals = [
        { label: 'Visitors', value: analyticsData?.total_visitors ?? '—' },
        { label: 'Questions asked', value: analyticsData?.total_messages ?? '—' },
        { label: 'Average visit', value: formatVisit(analyticsData?.avg_session_duration_sec) },
        { label: 'Questions per visit', value: analyticsData?.avg_messages_per_session || '—' },
    ];
    const peak = analyticsData?.peak_hours;
    const peakMax = hasPeak(peak) ? Math.max(...peak) : 0;
    const busiest = hasPeak(peak) ? peak.indexOf(peakMax) : -1;

    const choose = (name) => {
        setChosen(name);
        if (stacked()) requestAnimationFrame(() => detailRef.current?.scrollIntoView({ block: 'start' }));
    };

    const convert = async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        setConverting(true);
        try {
            const formData = new FormData();
            formData.append('file', file);
            const res = await apiFetch('/api/convert', { auth: true, method: 'POST', body: formData });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Conversion failed');
            onToast(`Made ${projectTitle(data.dataset_filename)} from your file. Getting ready to answer.`, 'success');
            onConvertFile && onConvertFile();
        } catch (err) {
            onToast(`Could not convert the file. ${err.message}`);
        } finally {
            setConverting(false);
            e.target.value = '';
        }
    };

    const drop = (e) => {
        e.preventDefault();
        setDragging(false);
        if (e.dataTransfer.files?.length) onFileSelect({ target: { files: e.dataTransfer.files } });
    };

    return (
        <div className="dash">
            <header className="dash-bar">
                <span className="pc-mark">Lumira</span>
                <button type="button" className="pc-btn pc-btn--small" onClick={onLogout}>
                    <LogOut size={16} aria-hidden="true" /> Log out
                </button>
            </header>

            <main className="dash-main">
                <div className="dash-head">
                    <div>
                        <p className="pc-cap pc-cap--accent">Exhibitor desk</p>
                        <h1 className="pc-serif">Your projects</h1>
                    </div>
                    <button type="button" className="pc-btn pc-btn--primary" onClick={() => fileInputRef.current.click()}>
                        <FileUp size={18} aria-hidden="true" /> Upload a project PDF
                    </button>
                </div>

                <input type="file" ref={fileInputRef} onChange={onFileSelect} hidden accept="application/pdf" />
                <input type="file" ref={convertInputRef} onChange={convert} hidden accept=".pdf,.txt,.docx" />

                <section className="dash-totals" aria-label="Visitor stats for all projects">
                    <dl className="dash-stats">
                        {totals.map((stat) => (
                            <div key={stat.label}>
                                <dt className="pc-cap">{stat.label}</dt>
                                <dd className="pc-serif">{stat.value}</dd>
                            </div>
                        ))}
                    </dl>
                    <div className="dash-peak">
                        <div className="dash-peak-head">
                            <p className="pc-cap">Busiest hours · all projects</p>
                            <div className="dash-peak-actions">
                                <button type="button" className="pc-btn pc-btn--small" onClick={onRefreshAnalytics}>
                                    <RefreshCw size={14} aria-hidden="true" /> Refresh
                                </button>
                                <button
                                    type="button"
                                    className="pc-btn pc-btn--small pc-btn--danger"
                                    onClick={() => {
                                        if (window.confirm('This will permanently wipe ALL visitor counts, messages, and session history. This cannot be undone.\n\nAre you sure?')) {
                                            onClearAnalytics && onClearAnalytics();
                                        }
                                    }}
                                >
                                    Clear stats
                                </button>
                            </div>
                        </div>
                        {hasPeak(peak) ? (
                            <>
                                <div className="dash-bars" role="img" aria-label={`Busiest at ${busiest}:00 with ${peakMax} questions`}>
                                    {HOURS.map((hour) => (
                                        <span
                                            key={hour}
                                            title={`${hour}:00 — ${peak[hour] ?? 0} questions`}
                                            style={{ height: `${Math.max(((peak[hour] ?? 0) / peakMax) * 100, 2)}%` }}
                                        />
                                    ))}
                                </div>
                                <div className="dash-axis" aria-hidden="true"><span>0:00</span><span>6:00</span><span>12:00</span><span>18:00</span><span>23:00</span></div>
                            </>
                        ) : (
                            <p className="dash-quiet">No questions yet. The chart fills in as visitors ask.</p>
                        )}
                    </div>
                </section>

                <div className="dash-body">
                    <section className="dash-list" aria-label="Projects">
                        {files.length === 0 ? (
                            <div className="dash-empty">
                                <p className="pc-serif">No projects yet.</p>
                                <p>Upload a project PDF to get its QR code.</p>
                            </div>
                        ) : (
                            <ul>
                                {files.map((f) => {
                                    const status = qrStatus(f.qr_state);
                                    return (
                                        <li key={f.name}>
                                            <button
                                                type="button"
                                                className="dash-row"
                                                aria-current={f.name === selectedName ? 'true' : undefined}
                                                onClick={() => choose(f.name)}
                                            >
                                                <span className="dash-row-text">
                                                    <span className="dash-row-title pc-serif">{projectTitle(f.name)}</span>
                                                    <span className="dash-row-meta">{f.name} · {f.size}</span>
                                                    <span className="dash-row-meta">{visitsLine(analyticsData?.projects?.[f.name])}</span>
                                                    {f.index === 'building' && <span className="dash-row-note">Getting ready to answer…</span>}
                                                    {f.index === 'failed' && (
                                                        <span className="dash-row-note dash-row-note--error">
                                                            Lumira can't read this PDF: {f.index_error || 'unknown reason'}. Upload a text PDF instead.
                                                        </span>
                                                    )}
                                                </span>
                                                <span className="pc-status" data-tone={status.tone}>{status.word}</span>
                                            </button>
                                        </li>
                                    );
                                })}
                            </ul>
                        )}

                        <div
                            className="dash-drop"
                            data-dragging={dragging || undefined}
                            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
                            onDragLeave={() => setDragging(false)}
                            onDrop={drop}
                        >
                            Drop a PDF here, or{' '}
                            <button type="button" className="dash-link" onClick={() => fileInputRef.current.click()}>choose a file</button>
                            {' '}· PDF only
                        </div>
                        <p className="dash-convert">
                            Have a Word or text file?{' '}
                            <button type="button" className="dash-link" disabled={converting} onClick={() => convertInputRef.current.click()}>
                                {converting ? 'Converting…' : 'Convert it'}
                            </button>
                        </p>
                    </section>

                    {selected && (
                        <DetailPanel
                            ref={detailRef}
                            file={selected}
                            stats={analyticsData?.projects?.[selected.name]}
                            link={visitorLink(selected.name, visitorUrl)}
                            unreachable={phonesCannotOpen(visitorUrl)}
                            onShowQr={onShowQr}
                            onOpenChat={onOpenChat}
                            onToggleQr={onToggleQr}
                            onDestroyQr={onDestroyQr}
                            onRegenerateQr={onRegenerateQr}
                            onDeleteFile={onDeleteFile}
                        />
                    )}
                </div>
            </main>

            {/* QR Code Modal */}
            {showQrFor && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/90">
                    <div className="relative bg-slate-900 p-10 rounded-3xl max-w-md w-full text-center">
                        <button onClick={onCloseQr} className="absolute top-6 right-6 text-slate-400">Close</button>
                        <h3 className="text-2xl font-bold text-white mt-6 break-words">{showQrFor}</h3>
                        <AnimatedQR value={visitorLink(showQrFor, visitorUrl)} size={280} productName={showQrFor} />
                    </div>
                </div>
            )}
        </div>
    );
};

const DetailPanel = React.forwardRef(function DetailPanel(
    { file, stats, link, unreachable, onShowQr, onOpenChat, onToggleQr, onDestroyQr, onRegenerateQr, onDeleteFile },
    ref,
) {
    const status = qrStatus(file.qr_state);
    const title = projectTitle(file.name);
    const retired = file.qr_state === 'destroyed';
    return (
        <section className="dash-detail" ref={ref} aria-labelledby="dash-detail-title">
            <p className="pc-cap">Selected</p>
            <h2 id="dash-detail-title" className="pc-serif">{title}</h2>
            <p className="dash-row-meta">{visitsLine(stats)}</p>

            <div className="dash-qr">
                {retired ? (
                    <span className="dash-qr-retired">This QR is retired.</span>
                ) : (
                    <QrImage value={link} size={148} label={`QR code that opens Lumira for ${title}`} />
                )}
                <div>
                    <span className="pc-status" data-tone={status.tone}>{status.word}</span>
                    <p className="dash-quiet">
                        {status.tone === 'on' && 'Visitors can scan it now.'}
                        {status.tone === 'paused' && 'Scans show that it is paused.'}
                        {status.tone === 'retired' && 'Printed copies no longer open Lumira.'}
                    </p>
                </div>
            </div>

            {unreachable && !retired && (
                <p className="dash-warning" role="alert">
                    Phones can't open this code: it points at this laptop. Set PUBLIC_URL to your visitor address and restart Lumira.
                </p>
            )}

            <div className="dash-actions">
                {retired ? (
                    <button type="button" className="pc-btn pc-btn--primary pc-btn--small" onClick={() => onRegenerateQr && onRegenerateQr(file.name)}>
                        Make a new QR
                    </button>
                ) : (
                    <>
                        <button type="button" className="pc-btn pc-btn--primary pc-btn--small" onClick={() => onShowQr(file.name)}>Show QR to print</button>
                        <button type="button" className="pc-btn pc-btn--small" onClick={() => onOpenChat(file.name)}>Try it as a visitor</button>
                        <button type="button" className="pc-btn pc-btn--small" onClick={() => onToggleQr && onToggleQr(file.name)}>
                            {file.qr_state === 'active' ? 'Pause QR' : 'Turn QR on'}
                        </button>
                        <button
                            type="button"
                            className="pc-btn pc-btn--small"
                            onClick={() => {
                                if (window.confirm(`PERMANENTLY destroy QR for "${file.name}"?\n\nThis will invalidate all printed/shared QR copies.\nYou can regenerate a NEW QR afterwards.\n\nThe dataset and analytics will NOT be deleted.`)) {
                                    onDestroyQr && onDestroyQr(file.name);
                                }
                            }}
                        >
                            Retire QR
                        </button>
                    </>
                )}
                <button type="button" className="pc-btn pc-btn--small pc-btn--danger" onClick={() => onDeleteFile(file.name)}>Delete project</button>
            </div>
        </section>
    );
});

export default Dashboard;
