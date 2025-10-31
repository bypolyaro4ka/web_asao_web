document.addEventListener('DOMContentLoaded', function () {
    var contentWrapper = document.getElementById('content');
    if (!contentWrapper) {
        return;
    }

    var trackedModals = document.querySelectorAll('[data-blur-background]');
    if (!trackedModals.length) {
        return;
    }

    var openCount = 0;

    function addBlur() {
        openCount += 1;
        if (openCount === 1) {
            contentWrapper.classList.add('blurred');
        }
    }

    function removeBlur() {
        openCount = Math.max(openCount - 1, 0);
        if (openCount === 0) {
            contentWrapper.classList.remove('blurred');
        }
    }

    trackedModals.forEach(function (modalEl) {
        modalEl.addEventListener('show.bs.modal', addBlur);
        modalEl.addEventListener('hidden.bs.modal', removeBlur);
    });
});