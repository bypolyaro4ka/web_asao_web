document.addEventListener('DOMContentLoaded', function () {
    var menuElement = document.getElementById('headerNavigation');
    if (!menuElement) {
        return;
    }

    menuElement.addEventListener('click', function (event) {
        var trigger = event.target.closest('[data-header-nav-action]');
        if (!trigger) {
            return;
        }
        var collapseInstance = bootstrap.Collapse.getInstance(menuElement);
        if (!collapseInstance) {
            collapseInstance = new bootstrap.Collapse(menuElement, {toggle: false});
        }
        collapseInstance.hide();
    });
});