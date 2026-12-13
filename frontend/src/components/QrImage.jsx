import React, { useEffect, useState } from 'react';
import QRCode from 'qrcode';

// A still QR code, dark on white with a full quiet zone, so phones read it from a screen.
export default function QrImage({ value, size = 160, label }) {
    const [src, setSrc] = useState(null);

    useEffect(() => {
        let live = true;
        QRCode.toDataURL(value, { errorCorrectionLevel: 'M', margin: 4, width: size * 2, color: { dark: '#120c2b', light: '#ffffff' } })
            .then((url) => { if (live) setSrc(url); })
            .catch((err) => console.warn('could not draw the QR code', err));
        return () => { live = false; };
    }, [value, size]);

    return (
        <span className="qr-image" style={{ width: size, height: size }}>
            {src && <img src={src} width={size} height={size} alt={label} />}
        </span>
    );
}
