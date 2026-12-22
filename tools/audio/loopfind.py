"""Loop finder for rendered music, by spectral comparison (the arcade sequencer's repeats are not sample-exact:
sample correlation of a repeat reached only 0.93 on track 02). Host tool; tier MAME render, nobody has listened."""
import numpy as np
RATE = 44100
NFFT, HOP, NB = 2048, 1024, 48

def features(m):
    n = (len(m) - NFFT) // HOP
    win = np.hanning(NFFT).astype(np.float32)
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    S = np.abs(np.fft.rfft(m[idx] * win, axis=1))
    edges = np.unique(np.geomspace(4, NFFT // 2, NB + 1).astype(int))
    F = np.stack([S[:, a:b].sum(axis=1) for a, b in zip(edges[:-1], edges[1:])], axis=1)
    F = np.log1p(F / 50.0)
    F -= F.mean(axis=1, keepdims=True)
    F /= (np.linalg.norm(F, axis=1, keepdims=True) + 1e-6)
    return F

def sim_by_lag(F, lo_frames, hi_frames, t0, span):
    A = F[t0:t0 + span]
    out = {}
    for L in range(lo_frames, hi_frames + 1):
        B = F[t0 + L:t0 + L + span]
        k = min(len(A), len(B))
        if k < span // 2: break
        out[L] = float((A[:k] * B[:k]).sum(axis=1).mean())
    return out

def find_loop(x, min_period_s=6.0, max_period_s=140.0):
    m = x.astype(np.float32).mean(axis=1) if x.ndim == 2 else x.astype(np.float32)
    n = len(m)
    if n < 20 * RATE or np.abs(m).max() < 50:
        return {"found": False, "why": "short or silent"}
    F = features(m)
    nf = len(F)
    span = int(20 * RATE / HOP)
    t0 = int(nf * 0.25)
    lo, hi = int(min_period_s * RATE / HOP), min(int(max_period_s * RATE / HOP), nf - t0 - span // 2)
    if hi <= lo: return {"found": False, "why": "render too short"}
    sims = sim_by_lag(F, lo, hi, t0, span)
    Ls = np.array(sorted(sims)); S = np.array([sims[l] for l in Ls])
    best = S.max()
    # the loop is the longest lag whose similarity is within 0.015 of the best (sub-periods of the loop also match)
    ok = Ls[S >= best - 0.015]
    L = int(Ls[int(np.argmax(S))]) if best >= 0.85 else None
    if L is not None:
        # the loop is the shortest divisor of the best lag that matches nearly as well (a 4-phrase song repeats at 1/4 too)
        for k in range(6, 1, -1):
            d = int(round(L / k))
            if d in sims and sims[d] >= best - 0.01 and d * HOP >= min_period_s * RATE:
                L = d; break
    if L is None:
        return {"found": False, "best_sim": round(float(best), 3), "why": "no lag matched"}
    # waveform refine of the period (splice point): best normalised corr over +-3 frames, sample steps of 64
    P0 = L * HOP
    probe = m[t0 * HOP: t0 * HOP + 3 * RATE]
    cand = range(P0 - 3 * HOP, P0 + 3 * HOP + 1, 16)
    def c(p):
        b = m[t0 * HOP + p: t0 * HOP + p + len(probe)]
        return float(np.dot(probe, b) / (np.linalg.norm(probe) * np.linalg.norm(b) + 1e-6)) if len(b) == len(probe) else -1
    P = max(cand, key=c)
    # earliest loop start: first frame whose next 5 s match the same frames one period later
    s_ok = float(np.median([sims[l] for l in (L,)]))
    w5 = int(5 * RATE / HOP)
    sim_t = np.array([float((F[t:t + w5] * F[t + L:t + L + w5]).sum(axis=1).mean()) for t in range(0, nf - L - w5)])
    thr = s_ok - 0.04
    L0f = next((t for t in range(len(sim_t)) if sim_t[t] >= thr), None)
    if L0f is None: return {"found": False, "why": "no start", "best_sim": round(float(best), 3)}
    L0 = L0f * HOP
    return {"found": True, "period": int(P), "loop_start": int(L0), "period_s": round(P / RATE, 3), "loop_start_s": round(L0 / RATE, 3),
            "sim": round(s_ok, 3), "wave_corr_probe": round(c(P), 3), "similar_lags_s": [round(float(l) * HOP / RATE, 2) for l in ok[:8]]}
