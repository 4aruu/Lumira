import React from 'react';

// The phone shows the real visitor screen (/?demo) drawn at a phone's width, then scaled to fit,
// so it always matches what visitors see. It is a picture: it can't be focused or pressed.
const SCREEN = { width: 276, height: 616 };
const PHONE_WIDTH = 390;
const SCALE = SCREEN.width / PHONE_WIDTH;

export default function PhoneDemo() {
    return (
        <div className="pd-phone">
            <div className="pd-notch" aria-hidden="true" />
            <div className="pd-screen">
                <iframe
                    src="/?demo"
                    title="A visitor asking Lumira about the GUARD project"
                    tabIndex={-1}
                    loading="lazy"
                    style={{
                        width: `${PHONE_WIDTH}px`,
                        height: `${SCREEN.height / SCALE}px`,
                        transform: `scale(${SCALE})`,
                    }}
                />
            </div>
        </div>
    );
}
