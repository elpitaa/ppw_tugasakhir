(() => {
    const sidebar = document.getElementById("app-sidebar");
    const toggle = document.getElementById("menu-toggle");
    const backdrop = document.getElementById("sidebar-backdrop");

    if (!sidebar || !toggle || !backdrop) {
        return;
    }

    const setOpen = (isOpen) => {
        sidebar.classList.toggle("is-open", isOpen);
        backdrop.classList.toggle("is-visible", isOpen);
        toggle.setAttribute("aria-expanded", String(isOpen));
    };

    toggle.addEventListener("click", () => {
        setOpen(!sidebar.classList.contains("is-open"));
    });
    backdrop.addEventListener("click", () => setOpen(false));
    sidebar.querySelectorAll("a").forEach((link) => {
        link.addEventListener("click", () => setOpen(false));
    });
})();
