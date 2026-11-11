

// ========== VERSIÓN GRATIS / PREMIUM y HERRAMIENTAS DESDE EL CHAT v1.1.0 ==========
// Gratis: Eliminar Silencios, Zooms automáticos, Galerías (buscador de recursos) y mostrar/ocultar funciones.
// Premium: chat con IA, adjuntos (imagen, video, archivo), dictado por voz, Chat/Recursos, YouTube y el resto de herramientas.
(function pivotPlanLocks() {
    const PREMIUM_TOOLS = ['upload-image-btn', 'upload-video-btn', 'upload-file-btn', 'voice-input-btn'];
    function refreshLocks() {
        const locked = typeof isLicenseBlocked === 'function' && isLicenseBlocked('adjuntos');
        PREMIUM_TOOLS.forEach(id => {
            const b = document.getElementById(id);
            if (!b) return;
            b.classList.toggle('locked', locked);
            if (locked) b.setAttribute('data-locked', 'true'); else b.removeAttribute('data-locked');
            const base = b.getAttribute('data-title') || b.getAttribute('title') || '';
            if (!b.getAttribute('data-title')) b.setAttribute('data-title', base);
            b.title = locked ? base + ' (Premium)' : base;
        });
    }
    // Se revisa antes que los clics propios de cada botón (fase de captura)
    document.addEventListener('click', e => {
        const b = e.target.closest && e.target.closest(PREMIUM_TOOLS.map(id => '#' + id).join(','));
        if (!b || !(typeof isLicenseBlocked === 'function' && isLicenseBlocked('adjuntos'))) return;
        if (b.id === 'voice-input-btn' && typeof isRecording !== 'undefined' && isRecording) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        showLicensePopup(b.id === 'voice-input-btn'
            ? 'Hablar con la IA por voz es Premium. Ingresa tu clave para desbloquearlo.'
            : 'Adjuntar imágenes, videos y archivos para la IA es Premium. Ingresa tu clave para desbloquearlo.');
    }, true);
    const orig = applyLicenseRestrictions;
    applyLicenseRestrictions = function (hasFullAccess) {
        orig(hasFullAccess);
        refreshLocks();
        try { if (typeof window.pivotRunStatusChecks === 'function') window.pivotRunStatusChecks(false); } catch (e) {}
    };
    refreshLocks();
})();

// La IA del chat (o la voz) abre la herramienta que corresponde, ya preparada
function pivotOpenTool(req) {
    if (!req || !req.tool) return;
    const p = req.preset || {};
    const t = req.tool;
    const premium = msg => { if (typeof isLicenseBlocked === 'function' && isLicenseBlocked('/action ' + t)) { showLicensePopup(msg); return true; } return false; };
    if (premium('Esta herramienta es Premium. Ingresa tu clave para desbloquearla.')) return;
    try {
        if (t === 'clips' && window.openClipsModal) openClipsModal(p.modo || 'reels');
        else if (t === 'estrategia' && window.openStratModal) openStratModal(p.modo || 'director');
        else if (t === 'estructura' && window.openStructModal) openStructModal();
        else if (t === 'kit' && window.openKitModal) openKitModal();
        else if (t === 'multicam' && window.openMulticamModal) openMulticamModal();
        else if (t === 'crear_reel' && window.openReelModal) {
            openReelModal();
            const ta = document.getElementById('rl-text');
            if (ta && req.text) { ta.value = req.text; ta.dispatchEvent(new Event('input')); }
        } else if (t === 'recursos') {
            const ms = document.getElementById('mode-select'), ts = document.getElementById('type-select');
            if (ms && !ms.disabled) {
                ms.value = 'recursos';
                if (typeof updateDropdowns === 'function') updateDropdowns();
                if (ts && p.tipo && ts.querySelector(`option[value="${p.tipo}"]`)) { ts.value = p.tipo; ts.dispatchEvent(new Event('change')); }
                ms.dispatchEvent(new Event('change'));
            }
            if (req.text) { promptInput.value = req.text; promptInput.dispatchEvent(new Event('input')); }
            promptInput.focus();
            addMessage('🎨 Modo Recursos listo. Revisa el tipo, el formato y la descripción, y pulsa enviar.', 'ai');
        }
    } catch (e) { console.error('[pivotOpenTool]', e); }
}
