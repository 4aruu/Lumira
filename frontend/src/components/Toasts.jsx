import React from 'react';
import { Check, CircleAlert, X } from 'lucide-react';
import './Toasts.css';

// Short notes after an exhibitor action. App.jsx owns their timing (5 s) and the list;
// this only draws them, newest at the bottom, each with a word as well as a colour. The list
// is a live region that is always on the page, so screen readers hear each new note; an error
// is an alert and interrupts.
export default function Toasts({ toasts, onDismiss }) {
    return (
        <div className="toasts" aria-live="polite">
            {toasts.map((toast) => {
                const ok = toast.type === 'success';
                const Icon = ok ? Check : CircleAlert;
                return (
                    <div key={toast.id} className="toast" data-tone={ok ? 'ok' : 'error'} role={ok ? undefined : 'alert'}>
                        <Icon className="toast-icon" size={18} aria-hidden="true" />
                        <div className="toast-text">
                            <p className="pc-cap">{ok ? 'Done' : 'Error'}</p>
                            <p>{toast.message}</p>
                        </div>
                        <button type="button" className="toast-dismiss" aria-label="Dismiss" onClick={() => onDismiss(toast.id)}>
                            <X size={16} aria-hidden="true" />
                        </button>
                    </div>
                );
            })}
        </div>
    );
}
