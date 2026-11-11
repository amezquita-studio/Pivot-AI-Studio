

// v1.1.0: el botón "Actualizar" de la cabecera recarga el panel (antes no hacía nada)
(function () {
    const b = document.getElementById('update-btn');
    if (!b) return;
    b.title = 'Recargar el panel de Pivot';
    b.addEventListener('click', () => {
        try { if (typeof pivotBusy !== 'undefined' && pivotBusy) { addMessage('⏳ Espera a que termine la tarea actual antes de recargar el panel.', 'ai'); return; } } catch (e) {}
        location.reload();
    });
})();
