import React from 'react';
import { projectTitle } from '../placard';
import './StatusScreen.css';

// A visitor scanned a QR the exhibitor has paused ('inactive') or retired ('destroyed').
const QrUnavailable = ({ projectName, reason }) => {
    const retired = reason === 'destroyed';
    return (
        <main className="status-screen">
            <div className="status-body">
                <span className="pc-mark">Lumira</span>
                <p className="pc-cap status-project" data-tone={retired ? 'retired' : 'paused'}>
                    {projectName ? projectTitle(projectName) : 'Unknown'}
                </p>
                <h1 className="pc-serif">{retired ? 'QR code expired' : 'Project unavailable'}</h1>
                <p className="status-text">
                    {retired
                        ? 'This QR code has been permanently retired by the exhibitor. It is no longer valid. This event has ended. Thank you for visiting.'
                        : 'This project is currently not active. The exhibitor has not yet enabled access. Please check back later or contact the exhibitor.'}
                </p>
            </div>
        </main>
    );
};

export default QrUnavailable;
