// Mengambil elemen-elemen HTML yang dibutuhkan JavaScript.
const form = document.getElementById("crawlForm");
const crawlButton = document.getElementById("crawlButton");
const errorMsg = document.getElementById("errorMsg");
const warningMsg = document.getElementById("warningMsg");
const statusText = document.getElementById("statusText");
const endpoints = form.dataset;

// Menyimpan instance visualisasi graph agar graph lama bisa dihancurkan
// sebelum hasil crawling baru ditampilkan.
let cy;

// Fungsi ini dijalankan ketika form "Start Crawling" dikirim.
form.addEventListener("submit", async (event) => {
  // Cegah browser me-reload halaman seperti form HTML biasa.
  event.preventDefault();

  // Bersihkan pesan lama dan nonaktifkan tombol agar tidak dikirim dua kali.
  errorMsg.textContent = "";
  warningMsg.textContent = "";
  crawlButton.disabled = true;

  // Ambil nilai input, lalu ubah menjadi objek yang akan dikirim ke backend.
  const payload = {
    url: document.getElementById("url").value.trim(),
    max_depth: document.getElementById("maxDepth").value,
    max_pages: document.getElementById("maxPages").value
  };

  try {
    // Kirim data JSON ke endpoint /start_crawl dengan metode POST.
    const response = await fetch(endpoints.startUrl, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload)
    });
    const data = await response.json();

    // Jika HTTP response mengandung error, tampilkan pesan dari backend.
    if (!response.ok) throw new Error(data.status || "Gagal memulai crawling.");

    // Jika crawling berhasil dimulai, cek perkembangannya secara berkala.
    statusText.textContent = "Sedang crawling...";
    pollStatus();
  } catch (error) {
    // Kembalikan keadaan tombol jika proses tidak dapat dimulai.
    errorMsg.textContent = error.message;
    statusText.textContent = "Crawling gagal dijalankan.";
    crawlButton.disabled = false;
  }
});

// Mengecek status crawler dari endpoint /status.
async function pollStatus() {
  try {
    // Ambil data statistik terbaru dari backend.
    const response = await fetch(endpoints.statusUrl);
    const data = await response.json();

    // Tampilkan jumlah halaman, tautan, dan persentase proses.
    document.getElementById("pagesCrawled").textContent = data.pages_crawled;
    document.getElementById("linksFound").textContent = data.links_found;
    document.getElementById("progressBar").style.width = `${data.progress}%`;
    document.getElementById("progressValue").textContent = data.progress;
    document.querySelector(".crawl-progress-track").setAttribute("aria-valuenow", data.progress);
    const warnings = data.warnings || [];
    if (data.warning_count > warnings.length) {
      warnings.push(`Ada ${data.warning_count - warnings.length} kegagalan akses lainnya.`);
    }
    warningMsg.textContent = warnings.join("\n");
    if (data.error) errorMsg.textContent = data.error;

    // Jika crawler masih berjalan, ulangi pengecekan setelah 700 milidetik.
    if (data.running) {
      statusText.textContent = `Memproses halaman (${data.progress}%)...`;
      setTimeout(pollStatus, 700);
    } else {
      // Jika crawler selesai, aktifkan tombol dan muat graph serta tabel ranking.
      statusText.textContent = "Crawling selesai.";
      crawlButton.disabled = false;
      await Promise.all([loadGraph(), loadPageRank()]);
    }
  } catch (_) {
    errorMsg.textContent = "Tidak dapat mengambil status crawling.";
    statusText.textContent = "Status crawling tidak dapat dimuat.";
    crawlButton.disabled = false;
  }
}

// Mengambil data graph dari backend dan menggambarnya memakai Cytoscape.
async function loadGraph() {
  // /graph mengembalikan daftar node halaman dan edge tautan.
  const response = await fetch(endpoints.graphUrl);
  if (!response.ok) throw new Error("Gagal memuat graph.");
  const graph = await response.json();
  document.getElementById("graphEmpty").hidden = graph.nodes.length > 0;

  // Hapus tampilan graph lama sebelum membuat tampilan hasil baru.
  if (cy) cy.destroy();

  cy = cytoscape({
    container: document.getElementById("cy"),

    // Gabungkan node dan edge menjadi data elemen Cytoscape.
    elements: [...graph.nodes, ...graph.edges],
    style: [
      {
        // Atur tampilan node, yaitu lingkaran yang mewakili satu halaman.
        selector: "node",
        style: {
          "label": "data(id)",
          "background-color": "#80bdec",
          "border-color": "#68a8d7",
          "border-width": 2,
          "width": 42,
          "height": 42,
          "color": "#16344f",
          "font-size": 16,
          "font-weight": "bold",
          "text-valign": "center",
          "text-halign": "center"
        }
      },
      {
        // Atur tampilan edge, yaitu garis berarah yang mewakili satu tautan.
        selector: "edge",
        style: {
          "width": 2,
          "line-color": "#91bfe2",
          "target-arrow-color": "#91bfe2",
          "target-arrow-shape": "triangle",
          "curve-style": "bezier",
          "arrow-scale": 1.2
        }
      }
    ],
    // Penempatan awal node dibuat melingkar.
    layout: {name: "circle", fit: true, padding: 38, avoidOverlap: true}
  });

  // Gunakan layout cose agar jarak dan hubungan node lebih mudah dilihat.
  cy.layout({name: "cose", animate: true, fit: true, padding: 35}).run();

  // Klik node akan membuka URL yang disimpan pada data node tersebut.
  cy.on("tap", "node", (event) => {
    const url = event.target.data("url");
    if (url) window.open(url, "_blank", "noopener,noreferrer");
  });
}

// Mengambil hasil PageRank dan memasukkannya ke dalam tabel HTML.
async function loadPageRank() {
  const response = await fetch(endpoints.pagerankUrl);
  if (!response.ok) throw new Error("Gagal memuat PageRank.");
  const ranking = await response.json();
  const tbody = document.getElementById("pagerankBody");
  const empty = document.getElementById("rankEmpty");

  // Kosongkan baris lama sebelum menambahkan hasil crawler terbaru.
  tbody.innerHTML = "";

  // ranking berisi satu objek untuk setiap halaman.
  ranking.forEach((item) => {
    const row = document.createElement("tr");

    // Ubah karakter berbahaya menjadi entity HTML.
    const link = escapeHtml(item.url);
    row.innerHTML =
      `<td>${item.rank}</td>` +
      `<td><a href="${link}" target="_blank" rel="noopener noreferrer">${escapeHtml(shortenUrl(item.url))}</a></td>` +
      `<td>${item.indegree}</td>` +
      `<td>${item.outdegree}</td>` +
      `<td>${item.pagerank.toFixed(4)}</td>`;
    tbody.appendChild(row);
  });

  // Tampilkan pesan kosong hanya jika tidak ada hasil ranking.
  empty.style.display = ranking.length ? "none" : "block";
}

// Memendekkan URL agar nama halaman lebih ringkas dalam tabel.
function shortenUrl(url) {
  try {
    const parsed = new URL(url);
    return parsed.hostname + (parsed.pathname === "/" ? "" : parsed.pathname);
  } catch (_) {
    return url;
  }
}

// Mencegah nilai URL ditafsirkan sebagai tag HTML berbahaya.
function escapeHtml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}
