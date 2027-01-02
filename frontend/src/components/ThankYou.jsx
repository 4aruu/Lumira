import React from 'react';
import './ChatView.css';

export default function ThankYou() {
    return (
        <main className="lum lum-bye">
            <svg viewBox="0 0 200 200" aria-hidden="true"><circle cx="100" cy="100" r="96" fill="currentColor" /></svg>
            <h1>Thanks for stopping by</h1>
            <p>To talk to me again, scan the QR code at any project.</p>
        </main>
    );
}
