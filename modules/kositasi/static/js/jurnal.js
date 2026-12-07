(() => {
    const dialog = document.getElementById("journal-dialog");
    if (!dialog) {
        return;
    }

    const setText = (id, value) => {
        document.getElementById(id).textContent = value || "Tidak tersedia";
    };

    document.querySelectorAll(".journal-detail").forEach((button) => {
        button.addEventListener("click", () => {
            setText("detail-title", button.dataset.title);
            setText("detail-authors", button.dataset.authors);
            setText("detail-year", button.dataset.year);
            setText("detail-journal", button.dataset.journal);
            setText("detail-source", button.dataset.source);
            setText("detail-abstract", button.dataset.abstract);
            const doi = document.getElementById("detail-doi");
            doi.textContent = button.dataset.doi || "Tidak tersedia";
            if (button.dataset.doi) {
                const link = document.createElement("a");
                link.href = `https://doi.org/${button.dataset.doi}`;
                link.target = "_blank";
                link.rel = "noopener";
                link.textContent = button.dataset.doi;
                doi.replaceChildren(link);
            }
            dialog.showModal();
        });
    });

    dialog.querySelector(".dialog-close").addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", (event) => {
        if (event.target === dialog) {
            dialog.close();
        }
    });
})();
