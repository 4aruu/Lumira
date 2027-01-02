import React from 'react';
import { ArrowLeft } from 'lucide-react';
import { projectTitle } from '../placard';
import './StatusScreen.css';

// A visitor scanned a QR whose project was deleted.
const DatasetNotFound = ({ projectName, onGoHome }) => (
    <main className="status-screen">
        <div className="status-body">
            <span className="pc-mark">Lumira</span>
            <p className="pc-cap status-project" data-tone="danger">{projectName ? projectTitle(projectName) : 'Unknown'}</p>
            <h1 className="pc-serif">Dataset not found</h1>
            <p className="status-text">
                The dataset this QR code points to has been deleted or no longer exists on the server.
                Please contact the exhibitor for an updated QR code.
            </p>
            {onGoHome && (
                <button type="button" className="pc-btn" onClick={onGoHome}>
                    <ArrowLeft size={16} aria-hidden="true" /> Go to Home Page
                </button>
            )}
        </div>
    </main>
);

export default DatasetNotFound;
