// The link a project's QR code opens. Phones reach Lumira at the visitor address (PUBLIC_URL on
// the server); without one, the code uses the address this dashboard was opened at.

const THIS_DEVICE = new Set(['localhost', '127.0.0.1', '[::1]', '::1']);

export function visitorLink(project, visitorUrl, here = window.location) {
    return `${visitorUrl || here.origin}/?project=${encodeURIComponent(project)}`;
}

// True when the code would send a phone to itself: no visitor address, and the dashboard is
// open at this laptop's own name.
export function phonesCannotOpen(visitorUrl, here = window.location) {
    return !visitorUrl && THIS_DEVICE.has(here.hostname);
}
