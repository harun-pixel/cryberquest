/**
 * CyberQuest AI — Persistent 1-Click Fullscreen Shell + Mobile Landscape + Desktop 1:1 Parity (v3)
 *
 * Cara kerja:
 * 1. User hanya diminta 1x klik di awal untuk masuk mode Layar Penuh (Fullscreen).
 * 2. Setelah diklik, sistem membungkus navigasi dalam Persistent Fullscreen Shell (iframe 100vw×100vh same-origin),
 *    sehingga perpindahan halaman (Dashboard → Peta → Investigasi → Hasil → Rapor) TETAP di mode Layar Penuh
 *    secara terus-menerus tanpa pernah keluar atau bertanya lagi!
 * 3. Jika user sendiri menekan Esc / keluar dari Layar Penuh, sistem menghormati pilihan user (tidak memaksa lagi)
 *    dan hanya menampilkan tombol kecil ⛶ di sudut kanan-bawah bila suatu saat ingin masuk Layar Penuh kembali.
 * 4. Khusus Mobile: tetap memaksa Landscape + viewport desktop 1:1 persis seperti tampilan laptop.
 */
(function () {
    "use strict";

    var IN_IFRAME = (function () {
        try { return window.self !== window.top; } catch (_e) { return true; }
    })();

    function isMobileDevice() {
        var ua = navigator.userAgent || "";
        var mobileUA = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini|Mobile/i.test(ua);
        var coarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
        var shortEdge = Math.min(window.screen.width || 9999, window.screen.height || 9999);
        return mobileUA || (coarse && shortEdge <= 920);
    }

    var IS_MOBILE = isMobileDevice();
    var DESKTOP_MIN_W = 1280;
    var DESKTOP_MAX_W = 1680;
    var TARGET_LAPTOP_H = 760;
    var STORAGE_USER_EXITED = "cq_fs_user_exited";

    var portraitOverlayEl = null;
    var fsGateEl = null;
    var fsMiniBtnEl = null;
    var shellActive = false;
    var hasEnteredFsOnce = false;

    function supportsFullscreen() {
        var el = document.documentElement;
        return Boolean(el && (el.requestFullscreen || el.webkitRequestFullscreen || el.msRequestFullscreen));
    }

    function isFullscreenNow() {
        return Boolean(
            document.fullscreenElement ||
            document.webkitFullscreenElement ||
            document.msFullscreenElement ||
            (window.innerHeight >= window.screen.height - 2 && window.innerWidth >= window.screen.width - 2)
        );
    }

    function userOptedOutFullscreen() {
        try { return sessionStorage.getItem(STORAGE_USER_EXITED) === "1"; } catch (_e) { return false; }
    }

    function setUserOptedOutFullscreen(val) {
        try {
            if (val) sessionStorage.setItem(STORAGE_USER_EXITED, "1");
            else sessionStorage.removeItem(STORAGE_USER_EXITED);
        } catch (_e) {}
    }

    function getPhysicalDims() {
        var sw = window.screen.width || window.innerWidth || 844;
        var sh = window.screen.height || window.innerHeight || 390;
        return { longEdge: Math.max(sw, sh), shortEdge: Math.min(sw, sh) };
    }

    function isPortraitNow() {
        if (!IS_MOBILE) return false;
        if (window.screen && window.screen.orientation && typeof window.screen.orientation.type === "string") {
            return window.screen.orientation.type.indexOf("portrait") === 0;
        }
        if (typeof window.orientation === "number") {
            return window.orientation === 0 || window.orientation === 180;
        }
        return window.innerHeight > window.innerWidth;
    }

    function applyDesktopViewport() {
        if (!IS_MOBILE) return;
        var dims = getPhysicalDims();
        var aspect = dims.longEdge / Math.max(1, dims.shortEdge);
        var targetW = Math.round(TARGET_LAPTOP_H * aspect);
        targetW = Math.max(DESKTOP_MIN_W, Math.min(DESKTOP_MAX_W, targetW));

        var meta = document.querySelector('meta[name="viewport"]');
        if (!meta) {
            meta = document.createElement("meta");
            meta.name = "viewport";
            document.head.appendChild(meta);
        }

        if (isPortraitNow() && !IN_IFRAME) {
            meta.setAttribute("content", "width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no");
        } else {
            var scale = (dims.longEdge / targetW).toFixed(4);
            meta.setAttribute(
                "content",
                "width=" + targetW + ", initial-scale=" + scale + ", minimum-scale=0.5, maximum-scale=3.0, user-scalable=yes, viewport-fit=cover"
            );
        }
    }

    function mountPersistentShell() {
        if (shellActive || IN_IFRAME) return;
        shellActive = true;

        var currentUrl = window.location.href;
        // Hapus konten lama di outer window dan ganti dengan full-bleed iframe agar Fullscreen TIDAK PERNAH putus saat pindah halaman!
        var frame = document.createElement("iframe");
        frame.id = "cqPersistentShellFrame";
        frame.src = currentUrl;
        frame.setAttribute("allow", "fullscreen; autoplay");
        frame.setAttribute("allowfullscreen", "true");
        frame.style.cssText = "position:fixed;inset:0;width:100vw;height:100vh;border:0;margin:0;padding:0;z-index:1;background:#030b14;";

        document.documentElement.style.cssText = "margin:0;padding:0;width:100%;height:100%;overflow:hidden;background:#030b14;";
        document.body.innerHTML = "";
        document.body.style.cssText = "margin:0;padding:0;width:100%;height:100%;overflow:hidden;background:#030b14;";
        document.body.appendChild(frame);

        // Sinkronkan URL & judul tab browser secara mulus setiap kali user berpindah halaman di dalam shell
        frame.addEventListener("load", function () {
            try {
                var innerWin = frame.contentWindow;
                var innerDoc = frame.contentDocument;
                if (innerWin && innerWin.location && innerWin.location.origin === window.location.origin) {
                    var nextPath = innerWin.location.pathname + innerWin.location.search + innerWin.location.hash;
                    if (window.location.pathname + window.location.search + window.location.hash !== nextPath) {
                        window.history.replaceState({}, "", nextPath);
                    }
                }
                if (innerDoc && innerDoc.title) {
                    document.title = innerDoc.title;
                }
            } catch (_e) {}
        });

        // Re-attach overlay portrait (mobile) & tombol mini fullscreen di atas iframe
        portraitOverlayEl = null;
        fsGateEl = null;
        fsMiniBtnEl = null;
        ensureStylesAndOverlays();
        syncAllStates();
    }

    async function requestFsAndMountShell() {
        setUserOptedOutFullscreen(false);
        var docEl = document.documentElement;
        try {
            if (!isFullscreenNow()) {
                if (docEl.requestFullscreen) {
                    await docEl.requestFullscreen({ navigationUI: "hide" });
                } else if (docEl.webkitRequestFullscreen) {
                    docEl.webkitRequestFullscreen();
                } else if (docEl.msRequestFullscreen) {
                    docEl.msRequestFullscreen();
                }
            }
            hasEnteredFsOnce = true;
            if (IS_MOBILE && window.screen && window.screen.orientation && window.screen.orientation.lock) {
                await window.screen.orientation.lock("landscape").catch(function () {});
            }
            if (!shellActive && !IN_IFRAME) {
                mountPersistentShell();
            }
        } catch (_err) {
            // Browser/iframe menolak Fullscreen API — jangan ganggu user lagi
            setUserOptedOutFullscreen(true);
        }
        setTimeout(syncAllStates, 100);
    }

    function ensureStylesAndOverlays() {
        if (!document.getElementById("cqScreenGuardStyle")) {
            var style = document.createElement("style");
            style.id = "cqScreenGuardStyle";
            style.textContent = [
                "html.cq-mobile-desktop-mode { -webkit-text-size-adjust: 100%; }",
                "/* Anti-terpotong & Scroll Vertikal Halus Khusus Mobile Landscape */",
                "html.cq-mobile-desktop-mode:not(.cq-portrait-blocked) body.investigation-body,",
                "html.cq-mobile-desktop-mode:not(.cq-portrait-blocked) body.celebration-page-body {",
                "  height: auto !important; min-height: 100vh !important; max-height: none !important;",
                "  overflow-y: auto !important; overflow-x: auto !important;",
                "  -webkit-overflow-scrolling: touch !important; touch-action: pan-x pan-y pinch-zoom !important;",
                "}",
                "html.cq-mobile-desktop-mode .q01-cinematic-stage,",
                "html.cq-mobile-desktop-mode .celebration-main-wrap {",
                "  height: auto !important; min-height: calc(100vh - 46px) !important; max-height: none !important;",
                "  overflow: visible !important; padding-bottom: 24px !important;",
                "}",
                "html.cq-mobile-desktop-mode .stage-page-view.active,",
                "html.cq-mobile-desktop-mode #stageView1.stage-page-view.active,",
                "html.cq-mobile-desktop-mode #stageView2.stage-page-view.active,",
                "html.cq-mobile-desktop-mode #stageView3.stage-page-view.active,",
                "html.cq-mobile-desktop-mode .q01-dual-deck,",
                "html.cq-mobile-desktop-mode .stage1-witness-column,",
                "html.cq-mobile-desktop-mode .stage1-interview-column,",
                "html.cq-mobile-desktop-mode .stage2-tools-column,",
                "html.cq-mobile-desktop-mode .stage2-message-column,",
                "html.cq-mobile-desktop-mode .stage3-workbench-card,",
                "html.cq-mobile-desktop-mode .stage3-evidence-full-card,",
                "html.cq-mobile-desktop-mode .stage3-diagnostic-grid,",
                "html.cq-mobile-desktop-mode .result-dashboard-grid,",
                "html.cq-mobile-desktop-mode .result-col-left,",
                "html.cq-mobile-desktop-mode .result-col-ml,",
                "html.cq-mobile-desktop-mode .result-col-right {",
                "  height: auto !important; max-height: none !important; overflow: visible !important;",
                "}",
                "html.cq-mobile-desktop-mode .stage-footer-actions,",
                "html.cq-mobile-desktop-mode .stage3-action-dock-modern {",
                "  position: static !important; flex-shrink: 0 !important; margin-top: 8px !important;",
                "  background: rgba(5, 16, 25, 0.94) !important;",
                "  border: 1px solid rgba(61, 209, 229, 0.28) !important;",
                "  padding: 8px 12px !important; border-radius: 10px !important;",
                "}",
                "html.cq-mobile-desktop-mode .modal-overlay,",
                "html.cq-mobile-desktop-mode .tool-modal-overlay {",
                "  align-items: flex-start !important; overflow-y: auto !important;",
                "  -webkit-overflow-scrolling: touch !important; padding: 14px 12px 28px !important;",
                "}",
                "html.cq-mobile-desktop-mode .modal-card,",
                "html.cq-mobile-desktop-mode .tool-modal-card {",
                "  max-height: none !important; overflow: visible !important; margin: auto !important;",
                "}",
                "html.cq-mobile-desktop-mode .room-detail-modal {",
                "  max-height: calc(100dvh - 10px) !important; overflow-y: auto !important;",
                "  -webkit-overflow-scrolling: touch !important;",
                "}",
                "html.cq-mobile-desktop-mode .room-detail-body .room-scene-panel {",
                "  min-height: 220px !important; height: 100% !important; touch-action: pan-y !important;",
                "}",
                "html.cq-mobile-desktop-mode .room-detail-footer {",
                "  position: sticky !important; bottom: 0 !important; z-index: 45 !important;",
                "  background: rgba(5, 19, 30, 0.98) !important;",
                "}",
                "html.cq-portrait-blocked, html.cq-portrait-blocked body { overflow: hidden !important; height: 100% !important; touch-action: none !important; }",
                "#cqLandscapeLockOverlay, #cqFullscreenGate {",
                "  position: fixed; inset: 0; z-index: 2147483647;",
                "  display: none; flex-direction: column; align-items: center; justify-content: center;",
                "  padding: 28px 22px; text-align: center;",
                "  font-family: 'Plus Jakarta Sans', system-ui, -apple-system, sans-serif;",
                "}",
                "#cqLandscapeLockOverlay {",
                "  background: radial-gradient(circle at 50% 25%, #0c2e48 0%, #041220 65%, #020810 100%);",
                "  color: #e6f6ff;",
                "}",
                "#cqFullscreenGate {",
                "  background: rgba(3, 12, 22, 0.86); backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);",
                "  color: #e6f6ff; cursor: pointer;",
                "}",
                "html.cq-portrait-blocked #cqLandscapeLockOverlay { display: flex !important; }",
                "html.cq-fs-needed:not(.cq-portrait-blocked) #cqFullscreenGate { display: flex !important; }",
                "#cqLandscapeLockOverlay .cq-rot-phone {",
                "  width: 66px; height: 108px; border: 4px solid #38bdf8; border-radius: 14px;",
                "  position: relative; margin-bottom: 24px; background: rgba(56,189,248,0.12);",
                "  box-shadow: 0 0 28px rgba(56,189,248,0.4);",
                "  animation: cqRotatePhone 2.2s ease-in-out infinite;",
                "}",
                "#cqLandscapeLockOverlay .cq-rot-phone::after {",
                "  content: ''; position: absolute; bottom: 8px; left: 50%; transform: translateX(-50%);",
                "  width: 18px; height: 3px; border-radius: 99px; background: #7dd3fc;",
                "}",
                "@keyframes cqRotatePhone {",
                "  0%, 18% { transform: rotate(0deg); }",
                "  48%, 78% { transform: rotate(-90deg); }",
                "  100% { transform: rotate(0deg); }",
                "}",
                ".cq-gate-card {",
                "  max-width: 440px; padding: 28px 26px; border-radius: 22px;",
                "  background: linear-gradient(150deg, rgba(8,36,58,0.96), rgba(4,18,32,0.98));",
                "  border: 1.5px solid rgba(56,189,248,0.55); box-shadow: 0 24px 64px rgba(0,0,0,0.65);",
                "  display: flex; flex-direction: column; align-items: center; gap: 12px;",
                "}",
                ".cq-fs-icon {",
                "  width: 62px; height: 62px; border-radius: 18px; display: grid; place-items: center;",
                "  font-size: 1.85rem; background: rgba(56,189,248,0.16); border: 1.5px solid rgba(56,189,248,0.5);",
                "  box-shadow: 0 0 24px rgba(56,189,248,0.35);",
                "}",
                ".cq-gate-card h2, #cqLandscapeLockOverlay h2 { margin: 0; font-size: 1.32rem; font-weight: 800; color: #fff; }",
                ".cq-gate-card p, #cqLandscapeLockOverlay p { margin: 0; max-width: 360px; font-size: 0.92rem; line-height: 1.55; color: #9ed3e8; }",
                ".cq-lock-btn {",
                "  margin-top: 6px; padding: 13px 24px; border-radius: 999px; border: 1px solid #67e8f9;",
                "  background: linear-gradient(135deg, #0284c7, #06b6d4); color: #fff;",
                "  font-size: 0.92rem; font-weight: 800; cursor: pointer;",
                "  box-shadow: 0 10px 28px rgba(6,182,212,0.42);",
                "}",
                ".cq-lock-hint { font-size: 0.76rem; color: #7db4cc; }",
                "#cqMiniFsBtn {",
                "  position: fixed; right: 14px; bottom: 14px; z-index: 2147483640;",
                "  display: none; align-items: center; gap: 6px; padding: 7px 12px;",
                "  border-radius: 999px; border: 1px solid rgba(56,189,248,0.55);",
                "  background: rgba(5,24,40,0.88); color: #bae6fd; font-size: 0.74rem; font-weight: 800;",
                "  cursor: pointer; box-shadow: 0 6px 18px rgba(0,0,0,0.45);",
                "  font-family: 'Plus Jakarta Sans', system-ui, sans-serif;",
                "}",
                "#cqMiniFsBtn:hover { background: #0284c7; color: #fff; }",
                "html.cq-fs-mini-visible:not(.cq-portrait-blocked):not(.cq-fs-needed) #cqMiniFsBtn { display: inline-flex !important; }"
            ].join("\n");
            document.head.appendChild(style);
        }

        if (IN_IFRAME) {
            // Di dalam Persistent Shell, tidak pernah tampilkan gate fullscreen atau tombol mini lagi
            return;
        }

        if (document.body && IS_MOBILE && !portraitOverlayEl) {
            portraitOverlayEl = document.createElement("div");
            portraitOverlayEl.id = "cqLandscapeLockOverlay";
            portraitOverlayEl.setAttribute("role", "dialog");
            portraitOverlayEl.setAttribute("aria-modal", "true");
            portraitOverlayEl.innerHTML =
                '<div class="cq-rot-phone" aria-hidden="true"></div>' +
                "<h2>Putar HP ke Posisi Landscape</h2>" +
                "<p>CyberQuest AI dirancang dengan tampilan layar penuh persis seperti di laptop. Miringkan perangkatmu ke posisi <strong>mendatar (landscape)</strong> untuk mulai bermain.</p>" +
                '<button type="button" class="cq-lock-btn" id="cqForceLandscapeBtn">⛶ Masuk Layar Penuh &amp; Landscape</button>' +
                '<div class="cq-lock-hint">Pastikan fitur Putar Otomatis (Auto-Rotate) aktif jika tidak berputar otomatis.</div>';
            document.body.appendChild(portraitOverlayEl);
            var lBtn = document.getElementById("cqForceLandscapeBtn");
            if (lBtn) lBtn.addEventListener("click", requestFsAndMountShell);
        }

        if (document.body && !fsGateEl) {
            fsGateEl = document.createElement("div");
            fsGateEl.id = "cqFullscreenGate";
            fsGateEl.setAttribute("role", "dialog");
            fsGateEl.setAttribute("aria-modal", "true");
            fsGateEl.innerHTML =
                '<div class="cq-gate-card">' +
                '  <div class="cq-fs-icon">⛶</div>' +
                '  <h2>Masuk Mode Layar Penuh</h2>' +
                '  <p>Klik <strong>1 kali saja</strong> di sini untuk mengunci mode <strong>Layar Penuh permanen</strong> sepanjang permainan sampai kamu sendiri yang keluar.</p>' +
                '  <button type="button" class="cq-lock-btn" id="cqEnterFsBtn">⛶ Aktifkan Layar Penuh Sekarang</button>' +
                '  <div class="cq-lock-hint">Tidak akan ditanyakan lagi saat pindah halaman / kasus.</div>' +
                "</div>";
            document.body.appendChild(fsGateEl);
            fsGateEl.addEventListener("click", requestFsAndMountShell);
        }

        if (document.body && !fsMiniBtnEl) {
            fsMiniBtnEl = document.createElement("button");
            fsMiniBtnEl.id = "cqMiniFsBtn";
            fsMiniBtnEl.type = "button";
            fsMiniBtnEl.title = "Kembali ke Mode Layar Penuh";
            fsMiniBtnEl.textContent = "⛶ Layar Penuh";
            fsMiniBtnEl.addEventListener("click", requestFsAndMountShell);
            document.body.appendChild(fsMiniBtnEl);
        }
    }

    function syncAllStates() {
        if (IS_MOBILE) {
            document.documentElement.classList.add("cq-mobile-desktop-mode");
        }
        ensureStylesAndOverlays();
        applyDesktopViewport();

        if (IN_IFRAME) {
            return;
        }

        var portrait = isPortraitNow();
        document.documentElement.classList.toggle("cq-portrait-blocked", portrait);

        var fsActive = isFullscreenNow();
        if (fsActive) {
            hasEnteredFsOnce = true;
        }

        // Tampilkan gate HANYA sekali di awal jika belum fullscreen & user belum memilih keluar sendiri
        var needInitialGate = supportsFullscreen() && !fsActive && !userOptedOutFullscreen() && !hasEnteredFsOnce;
        document.documentElement.classList.toggle("cq-fs-needed", needInitialGate);

        // Jika user sendiri keluar dari fullscreen (Esc), jangan ganggu dengan gate — cukup tombol mini opsional
        var showMiniBtn = supportsFullscreen() && !fsActive && !needInitialGate;
        document.documentElement.classList.toggle("cq-fs-mini-visible", showMiniBtn);

        if (!portrait) {
            setTimeout(function () {
                window.dispatchEvent(new Event("resize"));
            }, 100);
        }
    }

    function handleFullscreenChange() {
        if (IN_IFRAME) return;
        if (!isFullscreenNow() && hasEnteredFsOnce) {
            // User sendiri yang menekan Esc / keluar dari layar penuh -> hormati, jangan paksa/tanya lagi!
            setUserOptedOutFullscreen(true);
        }
        syncAllStates();
    }

    applyDesktopViewport();

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", syncAllStates);
    } else {
        syncAllStates();
    }

    document.addEventListener("fullscreenchange", handleFullscreenChange);
    document.addEventListener("webkitfullscreenchange", handleFullscreenChange);
    window.addEventListener("orientationchange", function () { setTimeout(syncAllStates, 80); });
    window.addEventListener("resize", function () {
        if (IN_IFRAME) return;
        var portrait = isPortraitNow();
        var wasPortrait = document.documentElement.classList.contains("cq-portrait-blocked");
        if (portrait !== wasPortrait) {
            syncAllStates();
        }
    });
    if (window.screen && window.screen.orientation && window.screen.orientation.addEventListener) {
        window.screen.orientation.addEventListener("change", function () { setTimeout(syncAllStates, 60); });
    }
})();
