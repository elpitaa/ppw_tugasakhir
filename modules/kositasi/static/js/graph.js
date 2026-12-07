(() => {
    const container = document.getElementById("citation-graph");
    if (!container || !window.cytoscape) {
        return;
    }

    const status = document.getElementById("graph-status");
    const detail = document.getElementById("node-detail-content");
    const minWeight = document.getElementById("min-weight");
    const weightValue = document.getElementById("weight-value");
    const apiUrl = container.dataset.apiUrl;
    let graph;

    const showMessage = (message) => {
        detail.className = "node-detail-placeholder";
        detail.replaceChildren();
        const icon = document.createElement("i");
        icon.className = "bi bi-info-circle";
        const text = document.createElement("span");
        text.textContent = message;
        detail.append(icon, text);
    };

    const addDetail = (heading, values) => {
        detail.className = "node-detail-card";
        detail.replaceChildren();
        const title = document.createElement("h3");
        title.textContent = heading;
        detail.appendChild(title);
        values.forEach(([label, value]) => {
            if (!value) {
                return;
            }
            const paragraph = document.createElement("p");
            const key = document.createElement("strong");
            key.textContent = `${label}: `;
            paragraph.append(key, document.createTextNode(value));
            detail.appendChild(paragraph);
        });
    };

    const renderGraph = async () => {
        status.textContent = "Memuat jaringan...";
        const response = await fetch(`${apiUrl}?min_weight=${encodeURIComponent(minWeight.value)}`);
        if (!response.ok) {
            status.textContent = "Graf gagal dimuat.";
            throw new Error(`Permintaan graf gagal (${response.status})`);
        }
        const result = await response.json();
        status.textContent = `${result.nodes.length.toLocaleString("id-ID")} node ditampilkan · ${result.edges.length.toLocaleString("id-ID")} edge`;

        if (graph) {
            graph.destroy();
        }
        if (!result.nodes.length) {
            showMessage("Tidak ada edge pada bobot minimum ini. Turunkan filter atau ekstrak referensi.");
            return;
        }

        graph = cytoscape({
            container,
            elements: [...result.nodes, ...result.edges],
            minZoom: 0.08,
            maxZoom: 4,
            style: [
                {
                    selector: "node",
                    style: {
                        width: "mapData(count, 1, 15, 7, 28)",
                        height: "mapData(count, 1, 15, 7, 28)",
                        "background-color": "#4c7e9e",
                        "border-width": 1,
                        "border-color": "#fff",
                        color: "#405365",
                        "font-size": 8,
                        "text-wrap": "wrap",
                        "text-max-width": 90,
                        "text-valign": "bottom",
                        "text-margin-y": 5,
                        "text-background-color": "#fff",
                        "text-background-opacity": 0.82,
                        "text-background-padding": 2,
                    },
                },
                {
                    selector: "node.node-hover, node.search-match, node:selected",
                    style: {
                        label: "data(label)",
                        "font-size": 9,
                        "z-index": 10,
                        "background-color": "#d78a4c",
                        "border-color": "#fff",
                        "border-width": 3,
                    },
                },
                {
                    selector: "edge",
                    style: {
                        width: "mapData(weight, 1, 8, 0.7, 5)",
                        "line-color": "#a9bac6",
                        "curve-style": "bezier",
                        opacity: 0.58,
                    },
                },
                {
                    selector: "node:selected",
                    style: { "background-color": "#d4744e", "border-color": "#fff", "border-width": 3 },
                },
                {
                    selector: "edge:selected",
                    style: { "line-color": "#d4744e", opacity: 1 },
                },
            ],
            layout: { name: "cose", animate: false, fit: true, padding: 35, nodeRepulsion: 5400, idealEdgeLength: 85 },
        });

        graph.on("tap", "node", (event) => {
            const data = event.target.data();
            addDetail(data.title || data.label, [
                ["Kutipan", data.count],
                ["Penulis", data.authors],
                ["Tahun", data.year],
                ["DOI", data.doi],
                ["Teks referensi", data.text],
            ]);
        });
        graph.on("mouseover", "node", (event) => event.target.addClass("node-hover"));
        graph.on("mouseout", "node", (event) => event.target.removeClass("node-hover"));
        graph.on("tap", "edge", (event) => {
            const data = event.target.data();
            const left = graph.getElementById(data.source).data("label");
            const right = graph.getElementById(data.target).data("label");
            addDetail("Pasangan ko-sitasi", [
                ["Referensi A", left],
                ["Referensi B", right],
                ["Bobot", data.weight],
            ]);
        });
    };

    minWeight.addEventListener("input", () => {
        weightValue.textContent = minWeight.value;
    });
    minWeight.addEventListener("change", () => renderGraph().catch((error) => {
        status.textContent = error.message;
    }));

    document.getElementById("zoom-in").addEventListener("click", () => {
        if (graph) graph.zoom({ level: graph.zoom() * 1.25, renderedPosition: { x: graph.width() / 2, y: graph.height() / 2 } });
    });
    document.getElementById("zoom-out").addEventListener("click", () => {
        if (graph) graph.zoom({ level: graph.zoom() / 1.25, renderedPosition: { x: graph.width() / 2, y: graph.height() / 2 } });
    });
    document.getElementById("graph-reset").addEventListener("click", () => {
        if (graph) {
            graph.nodes().unlock();
            graph.layout({ name: "cose", animate: false, fit: true, padding: 35, nodeRepulsion: 5400, idealEdgeLength: 85 }).run();
        }
        document.getElementById("graph-search").value = "";
    });
    document.getElementById("graph-search").addEventListener("input", (event) => {
        if (!graph) return;
        graph.nodes().removeClass("search-match");
        const query = event.target.value.trim().toLocaleLowerCase();
        if (!query) return;
        const match = graph.nodes().filter((node) => node.data("label").toLocaleLowerCase().includes(query));
        if (match.length) {
            match.addClass("search-match");
            graph.animate({ fit: { eles: match, padding: 80 }, duration: 250 });
            match.first().select();
            const data = match.first().data();
            addDetail(data.title || data.label, [["Kutipan", data.count], ["Penulis", data.authors], ["Tahun", data.year], ["DOI", data.doi]]);
        }
    });

    renderGraph().catch((error) => {
        status.textContent = error.message;
        showMessage("Jaringan tidak dapat dimuat. Periksa terminal Flask untuk detail error.");
    });
})();
