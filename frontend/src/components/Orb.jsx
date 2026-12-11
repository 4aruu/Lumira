import React, { useEffect, useRef } from 'react';

const SIZE = 78; // radius, in a 200 x 200 drawing
const POINTS = 144;
const PARKED = 400; // where the eclipse waits, out of sight

/**
 * Lumira's orb: one flat shape that shows what she's doing.
 *
 *   idle       a disc, barely moving
 *   listening  opens into a ring that thickens with the visitor's voice
 *   hearing,
 *   thinking   a second disc passes over it, like an eclipse
 *   speaking   its edge ripples with Lumira's voice
 */
export default function Orb({ status, getLevel }) {
    const shapeRef = useRef(null);
    const eclipseRef = useRef(null);
    const statusRef = useRef(status);
    const getLevelRef = useRef(getLevel);

    useEffect(() => {
        statusRef.current = status;
        getLevelRef.current = getLevel;
    });

    useEffect(() => {
        const still = window.matchMedia('(prefers-reduced-motion: reduce)');
        const now = { level: 0, hole: 0, ripple: 0, size: SIZE };
        let frame;
        let before = performance.now();

        const draw = (ms) => {
            const t = still.matches ? 0 : ms / 1000;
            const doing = statusRef.current;
            const busy = doing === 'thinking' || doing === 'hearing';
            const loud = doing === 'listening' || doing === 'speaking' ? getLevelRef.current() : 0;

            // Moves toward a value over about this many milliseconds, however often we get to draw.
            const passed = ms - before;
            const toward = (name, value, over = 90) => { now[name] += (value - now[name]) * (1 - Math.exp(-passed / over)); };
            before = ms;
            toward('level', still.matches ? 0 : loud, 40);
            toward('hole', doing === 'listening' ? 0.72 - now.level * 0.3 : 0);
            toward('ripple', doing === 'speaking' ? 0.02 + now.level * 0.13 : doing === 'idle' ? 0.012 : 0);
            toward('size', doing === 'listening' ? SIZE + now.level * 14 : SIZE);

            let path = '';
            for (let i = 0; i < POINTS; i++) {
                const a = (i / POINTS) * Math.PI * 2;
                const bump = 0.5 * Math.sin(3 * a + t * 1.3) + 0.3 * Math.sin(5 * a - t * 2.1) + 0.2 * Math.sin(8 * a + t * 3.4);
                const r = now.size * (1 + now.ripple * bump);
                path += `${i ? 'L' : 'M'}${(100 + Math.cos(a) * r).toFixed(2)} ${(100 + Math.sin(a) * r).toFixed(2)}`;
            }
            const inner = now.hole * now.size;
            if (inner > 0.5) path += `ZM${100 + inner} 100A${inner} ${inner} 0 1 0 ${100 - inner} 100A${inner} ${inner} 0 1 0 ${100 + inner} 100`;
            shapeRef.current?.setAttribute('d', `${path}Z`);

            const across = still.matches ? 40 : 200 - ((ms / 2600) % 1) * 400;
            eclipseRef.current?.setAttribute('cx', busy ? 100 + across : PARKED);

            frame = requestAnimationFrame(draw);
        };
        frame = requestAnimationFrame(draw);
        return () => cancelAnimationFrame(frame);
    }, []);

    return (
        <svg className="orb" viewBox="0 0 200 200" aria-hidden="true">
            <path ref={shapeRef} fill="currentColor" fillRule="evenodd" />
            <circle ref={eclipseRef} cx={PARKED} cy="100" r={SIZE + 4} className="orb-eclipse" />
        </svg>
    );
}
