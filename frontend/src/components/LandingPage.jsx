import React from 'react';
import PhoneDemo from './PhoneDemo';
import './LandingPage.css';

const FACTS = [
    { label: 'Facts only', text: 'Nothing outside the PDF' },
    { label: 'Shows its source', text: 'Every answer names its page' },
    { label: 'Runs on this laptop', text: 'Speech and answers stay here' },
];

const STEPS = [
    { title: 'Upload the project PDF', text: 'One document per project, from the exhibitor portal.' },
    { title: 'Print its QR code', text: 'Put it on the stand, next to the project.' },
    { title: 'Visitors scan it and ask out loud', text: 'Lumira answers from the PDF and names the page.' },
];

export default function LandingPage({ onNavigate }) {
    const openPortal = () => onNavigate('exhibitor-login');
    return (
        <div className="lp">
            <header className="lp-bar">
                <span className="pc-mark">Lumira</span>
                <nav className="lp-nav" aria-label="Main">
                    <a className="pc-btn pc-btn--quiet" href="#how">How it works</a>
                    <button type="button" className="pc-btn pc-btn--small" onClick={openPortal}>Exhibitor portal</button>
                </nav>
            </header>

            <main>
                <section className="lp-hero" aria-labelledby="lp-title">
                    <p className="pc-cap">Exhibit companion</p>
                    <h1 id="lp-title" className="pc-serif">Every exhibit can <em>answer back</em>.</h1>
                    <p className="lp-lede pc-serif">
                        Scan the code on the stand, ask out loud, and hear the answer straight from the
                        project's own document.
                    </p>
                </section>

                <section className="lp-stage" aria-label="Lumira at a stand">
                    <div className="lp-phone"><PhoneDemo /></div>
                    <div className="lp-placard lp-placard--show">
                        <p className="pc-cap">On show</p>
                        <p className="lp-placard-title pc-serif">GUARD</p>
                        <p className="lp-placard-text">Gunshot detection on a tiny chip</p>
                    </div>
                    <div className="lp-placard lp-placard--exhibitors">
                        <p className="pc-cap">For exhibitors</p>
                        <p className="lp-placard-title lp-placard-title--small pc-serif">
                            Upload a PDF, print the QR, and Lumira does the talking.
                        </p>
                        <button type="button" className="pc-btn pc-btn--primary" onClick={openPortal}>Open portal</button>
                    </div>
                </section>

                <ul className="lp-facts" aria-label="What Lumira promises">
                    {FACTS.map((fact) => (
                        <li key={fact.label}>
                            <span className="pc-cap pc-cap--accent">{fact.label}</span>
                            <span className="pc-serif">{fact.text}</span>
                        </li>
                    ))}
                </ul>

                <section id="how" className="lp-how" aria-labelledby="lp-how-title">
                    <p className="pc-cap">How it works</p>
                    <h2 id="lp-how-title" className="pc-serif">Three steps from document to conversation.</h2>
                    <ol className="lp-steps">
                        {STEPS.map((step, n) => (
                            <li key={step.title} className="lp-placard">
                                <span className="pc-cap pc-cap--accent">{String(n + 1).padStart(2, '0')}</span>
                                <p className="lp-placard-title lp-placard-title--small pc-serif">{step.title}</p>
                                <p className="lp-placard-text">{step.text}</p>
                            </li>
                        ))}
                    </ol>
                </section>
            </main>

            <footer className="lp-foot">
                <span className="pc-mark">Lumira</span>
                <span>An exhibit companion that answers from the project's own document.</span>
            </footer>
        </div>
    );
}
