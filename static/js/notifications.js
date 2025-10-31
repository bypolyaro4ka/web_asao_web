function showNotification(message) {
    const existing = document.getElementById('dynamic-notification');
    if (existing) {
        if (typeof existing._cleanup === 'function') {
            existing._cleanup();
        }
        existing.remove();
    }
    const container = document.createElement('div');
    container.id = 'dynamic-notification';
    container.className = 'container position-fixed start-50 translate-middle-x';
    container.style.zIndex = '1080';
    container._timeoutId = null;

    const updatePosition = () => {
        const header = document.querySelector('header');
        let topOffset = 12;

        if (header) {
            const rect = header.getBoundingClientRect();
            topOffset = Math.max(rect.bottom, 0) + 12;
        }

        container.style.top = `${topOffset}px`;
    };

    container._cleanup = () => {
        window.removeEventListener('scroll', updatePosition);
        window.removeEventListener('resize', updatePosition);
        if (container._timeoutId !== null) {
            clearTimeout(container._timeoutId);
            container._timeoutId = null;
        }
        container._cleanup = null;
    };

    window.addEventListener('scroll', updatePosition);
    window.addEventListener('resize', updatePosition);
    container.innerHTML = `<div class="alert alert-custom alert-dismissible fade show" role="alert">${message}<button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button></div>`;
    document.body.appendChild(container);
    updatePosition();

    const alertEl = container.querySelector('.alert');
    if (alertEl) {
        const removeContainer = () => {
            if (typeof container._cleanup === 'function') {
                container._cleanup();
            }
            container.remove();
        };

        alertEl.addEventListener('closed.bs.alert', removeContainer, {once: true});

        container._timeoutId = setTimeout(() => {
            alertEl.classList.remove('show');
            alertEl.addEventListener('transitionend', removeContainer, {once: true});
        }, 5000);
    }
}