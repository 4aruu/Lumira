import React, { useState } from 'react';
import { cleanCode } from '../placard';

// One real input drawn as six slots, so pasting "123 456" and the phone's code autofill both
// work. No maxLength: it would cut a pasted "123 456" before cleanCode could tidy it.
export default function CodeInput({ id, value, onChange, describedBy }) {
    const [focused, setFocused] = useState(false);
    const slots = Array.from({ length: 6 }, (_, n) => value[n] ?? '');
    const current = Math.min(value.length, 5);
    return (
        <div className="code" data-focused={focused || undefined}>
            <input
                id={id}
                className="code-input"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
                autoFocus
                value={value}
                aria-describedby={describedBy}
                onChange={(e) => onChange(cleanCode(e.target.value))}
                onFocus={() => setFocused(true)}
                onBlur={() => setFocused(false)}
            />
            {slots.map((digit, n) => (
                <span key={n} className="code-slot" aria-hidden="true" data-current={focused && n === current ? '' : undefined}>
                    {digit}
                </span>
            ))}
        </div>
    );
}
