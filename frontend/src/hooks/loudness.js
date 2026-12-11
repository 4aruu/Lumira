/** How loud the sound going through an AnalyserNode is right now, from 0 to 1. */
export function loudness(analyser) {
    if (!analyser) return 0;
    const samples = new Uint8Array(analyser.fftSize);
    analyser.getByteTimeDomainData(samples);
    let sum = 0;
    for (const sample of samples) sum += ((sample - 128) / 128) ** 2;
    // Speech averages about 0.1, so this brings normal talking to around half.
    return Math.min(1, Math.sqrt(sum / samples.length) * 5);
}
