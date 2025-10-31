(function () {
    document.addEventListener('DOMContentLoaded', function () {
        var authModalElement = document.getElementById('authModal');
        if (!authModalElement) {
            return;
        }

        var tabButtons = authModalElement.querySelectorAll('[data-auth-tab]');
        var forms = authModalElement.querySelectorAll('.auth-form');
        var errorBoxes = authModalElement.querySelectorAll('[data-auth-error-box]');

        function clearErrorBoxes() {
            errorBoxes.forEach(function (box) {
                box.innerHTML = '';
                box.classList.add('d-none');
            });
            authModalElement.removeAttribute('data-has-auth-errors');
        }

        function hideErrorBox(target) {
            var errorBox = authModalElement.querySelector('[data-auth-error-box="' + target + '"]');
            if (!errorBox) {
                return;
            }
            errorBox.innerHTML = '';
            errorBox.classList.add('d-none');
            var hasVisibleErrors = Array.from(errorBoxes).some(function (box) {
                return !box.classList.contains('d-none');
            });
            if (!hasVisibleErrors) {
                authModalElement.removeAttribute('data-has-auth-errors');
            }
        }

        function switchTab(target) {
            var normalizedTarget = target === 'login' ? 'login' : 'register';

            tabButtons.forEach(function (button) {
                var tab = button.getAttribute('data-auth-tab');
                var isActive = tab === normalizedTarget;
                button.classList.toggle('active', isActive);
                button.classList.toggle('btn-primary', isActive);
                button.classList.toggle('btn-outline-primary', !isActive);
                button.setAttribute('aria-pressed', isActive ? 'true' : 'false');
            });

            forms.forEach(function (form) {
                var formTarget = form.getAttribute('data-auth-form');
                form.classList.toggle('d-none', formTarget !== normalizedTarget);
            });
        }

        forms.forEach(function (form) {
            form.addEventListener('input', function () {
                hideErrorBox(form.getAttribute('data-auth-form'));
            });
        });


        tabButtons.forEach(function (button) {
            button.addEventListener('click', function () {
                switchTab(button.getAttribute('data-auth-tab'));
            });
        });

        authModalElement.addEventListener('show.bs.modal', function (event) {
            var forcedTarget = authModalElement.getAttribute('data-force-auth-target');
            if (forcedTarget) {
                switchTab(forcedTarget);
                authModalElement.removeAttribute('data-force-auth-target');
                return;
            }

            var trigger = event.relatedTarget;
            var mode = trigger && trigger.getAttribute('data-auth-mode');
            switchTab(mode || 'register');
        });

        authModalElement.addEventListener('hidden.bs.modal', function () {
            forms.forEach(function (form) {
                form.reset();
            });
            switchTab('register');
            if (!authModalElement.hasAttribute('data-has-auth-errors')) {
                clearErrorBoxes();
            }
        });

        authModalElement.querySelectorAll('.auth-switch').forEach(function (link) {
            link.addEventListener('click', function (event) {
                event.preventDefault();
                var target = link.getAttribute('data-auth-target');
                switchTab(target || 'register');
            });
        });

        switchTab('register');

        var pendingForcedTarget = authModalElement.getAttribute('data-force-auth-target');
        if (pendingForcedTarget) {
            switchTab(pendingForcedTarget);
            authModalElement.removeAttribute('data-force-auth-target');
        }
    });
})();