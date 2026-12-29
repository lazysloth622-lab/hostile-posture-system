You are working on the HOSTILE ACTIVITY DETECTION SYSTEM (HADS) — an AI CCTV demo for the TCS Zeta Innovate hackathon. The backend is DONE and TESTED by another engineer. Your job is the FRONTEND only.

READ FIRST, IN THIS ORDER:
1. HADS_UI_SPEC.md (in repo root) — this is your full contract. It is FROZEN. Do not deviate from its API table, class names, or file rules.
2. frontend/index.html — the existing working dashboard you will REPLACE (keep its working JS patterns: WS reconnect, /stats polling, privacy toggle logic; rewrite the layout).

GROUND RULES (violations = wasted work):
- You may ONLY create/modify frontend/index.html. Do NOT touch core/, api/, tests/, run.py, requirements.txt, HADS_UI_SPEC.md.
- Single file, vanilla HTML/CSS/JS. NO frameworks, NO CDNs, NO external fonts/images/icons. It must work with the network unplugged.
- Same-origin only: fetch("/stats"), <img src="/video_feed">, WebSocket("/ws/alerts") — no absolute URLs, no CORS config.
- The 5 model classes are exactly: Aggressive person, Punching, Kicking, Weapon, Normal. Any other class name in UI text is a bug.
- No face recognition / identity concepts anywhere.

TASK LIST:
1. Rebuild frontend/index.html as a 4-page SPA (Dashboard / Live Detection / Video Upload / Analytics) per HADS_UI_SPEC.md §2–§5. Sidebar + header shell, collapsible sidebar.
2. Dashboard: greeting (hour-based), 4 KPI cards wired to /stats + /api/events, 3 quick-action buttons, RECENT ALERTS list (last 5 from /api/events).
3. Live Detection: <img> MJPEG left; right rail = PRIVACY toggle (POST /privacy), THREAT COUNTER (/stats.threats_total), PER-CLASS bars (zero-filled for all 5 classes); bottom ALERT FEED — WS cards (time, class, animated confidence bar, snapshot thumbnail); click → modal; "ACKNOWLEDGE & DISMISS" removes card from DOM only.
4. Video Upload: dropzone (.mp4/.mov/.avi/.mkv/.webm, ≤200 MB), ANALYZE VIDEO button, XHR upload with progress bar, POST /api/analyze (max_frames=300). While processing show: spinner + "Processing on CPU — ~1 s per frame. Do not close the tab." Result panel per spec §4.3: verdict header, stat row, per-class chips/bars, EVENT TIMELINE (sort events by t_seconds, click → snapshot modal), amber MOCK banner if note field present, red error toast on 4xx/5xx with server detail.
5. Analytics: session-local only, all charts hand-rolled (pure DOM bars/canvas): ACTIONS FREQUENCY (count primary_class), THREATS BY HOUR OF DAY (24 bins from event timestamps), CONFIDENCE DISTRIBUTION (bins 0.5/0.6/0.7/0.8/0.9+ from confidences), RECENT EVENTS table (last 10). Zero-events → single empty state with CTA to Video Upload. Tiny footer: "Session-local analytics · resets when backend restarts".
6. Header shows amber "MOCK MODE — simulated alerts" pill whenever /health demo_mode != "live". UTC clock, HH:MM:SS.
7. Mock banner, empty states, ACK/DISMISS, WS 2 s auto-reconnect, /stats polled every 2 s, ESC closes modal, all buttons keyboard-focusable.

DEFINITION OF DONE (verify yourself, in this order):
1. pytest tests/ → 15 passed (you didn't break anything).
2. uvicorn api.server:app --port 8000 → open http://localhost:8000 → all 4 sidebar pages render, zero console errors.
3. Live Detection shows moving boxes; PRIVACY ON → black feed with skeletons; OFF → camera/clip back.
4. Video Upload: upload demo_assets/test_brawl.mp4 → result panel fills: verdict header, 5 per-class bars (zeros ok), timeline with snapshot cards; NO console errors; spinner visible during processing.
5. Analytics shows real counts after one upload + one live alert; looks clean with zero events too.
6. DevTools → Network → Offline → reload → app still renders and switches pages.
7. Total file size ≤ ~60 KB. No console warnings about mixed content/CORS/CSP.

WHEN STUCK:
- Prefer dumb and working over clever and broken. CSS bars beat chart libs. Static paint beats animation.
- If an API returns something unexpected, log it and render an empty state — never crash the page.
- Do not "improve" the backend, the spec, or the model names. Freeze means freeze.

REPORT BACK when done (paste into chat): pytest output line, which pages verified OK/FAIL, any deviations from spec with reason.
