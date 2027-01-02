import React, { useEffect, useRef, useState } from 'react';
import { Download, X } from 'lucide-react';
import { projectTitle } from '../placard';
import { cardHost, downloadQrCard } from '../qrCard';
import QrImage from './QrImage';
import './QrModal.css';

// The QR to print, in the browser's own modal dialog: it keeps keyboard focus inside, closes
// with Escape, and hands focus back when it closes. The code is still: no particles, no glow.
export default function QrModal({ name, link, unreachable, onClose }) {
    const dialogRef = useRef(null);
    const [saving, setSaving] = useState(false);
    const [problem, setProblem] = useState('');
    const title = projectTitle(name);

    const onCloseRef = useRef(onClose);
    useEffect(() => { onCloseRef.current = onClose; }, [onClose]);
    const openerRef = useRef(null);

    // The close button, a click outside and Escape tell the dashboard directly, which removes
    // the dialog; its own close event is only a backup, since not every browser delivers it.
    // No close() on cleanup: a close() there would hide the window again when React re-runs
    // effects in development. Removing the dialog skips the browser's own focus return, so the
    // button that opened it gets focus back here (the call does nothing while the dialog is up).
    useEffect(() => {
        const dialog = dialogRef.current;
        if (!dialog) return undefined;
        if (!openerRef.current) openerRef.current = document.activeElement;
        const closed = () => onCloseRef.current();
        dialog.addEventListener('close', closed);
        if (!dialog.open) dialog.showModal();
        return () => {
            dialog.removeEventListener('close', closed);
            openerRef.current?.focus?.();
        };
    }, []);

    const close = () => onCloseRef.current();

    const download = async () => {
        setSaving(true);
        setProblem('');
        try {
            await downloadQrCard({ link, title, filename: name });
        } catch (err) {
            console.warn('could not make the QR card', err);
            setProblem('Could not make the QR card. Try again.');
        } finally {
            setSaving(false);
        }
    };

    return (
        <dialog
            ref={dialogRef}
            className="qrm"
            aria-labelledby="qrm-title"
            onClick={(e) => { if (e.target === e.currentTarget) close(); }}
            onKeyDown={(e) => { if (e.key === 'Escape') { e.preventDefault(); close(); } }}
        >
            <div className="qrm-body">
                <button type="button" className="pc-btn pc-btn--quiet qrm-close" onClick={close} aria-label="Close">
                    <X size={20} aria-hidden="true" />
                </button>
                <p className="pc-cap pc-cap--accent">QR to print</p>
                <h2 id="qrm-title" className="pc-serif">{title}</h2>
                <QrImage value={link} size={240} label={`QR code that opens Lumira for ${title}`} />
                <p className="qrm-host">Opens {cardHost(link)}</p>
                {unreachable && (
                    <p className="qrm-warning" role="alert">
                        Phones can't open this code: it points at this laptop. Set PUBLIC_URL to your visitor address and restart Lumira.
                    </p>
                )}
                <button type="button" className="pc-btn pc-btn--primary qrm-download" onClick={download} disabled={saving}>
                    <Download size={18} aria-hidden="true" /> {saving ? 'Making the card…' : 'Download QR card'}
                </button>
                {problem && <p className="qrm-problem" role="alert">{problem}</p>}
            </div>
        </dialog>
    );
}
