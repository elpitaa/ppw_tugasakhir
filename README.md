# PPW — Web Mining & Network Analysis

Aplikasi Flask multi-page untuk tugas Penggalian dan Penambangan Web. Kedua modul berjalan pada satu aplikasi dan satu port internal `5000`.

## Modul

- Beranda: `/`
- Web Crawling & PageRank: `/pagerank/`
- IoT Research & Co-Citation Analysis: `/kositasi/`
- Pemeriksaan kesehatan: `/healthz`

Seluruh menu Data Jurnal, Ekstraksi Referensi, Graf Ko-Sitasi, Analisis Ko-Sitasi, dan Tentang Proyek tersedia di sidebar Ko-Sitasi.

## Menjalankan secara lokal (PowerShell)

```powershell
Set-Location "E:\Semester 7\PPW\ppw_final"
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python app.py
```

Buka `http://127.0.0.1:5000`. Hentikan server dengan `Ctrl+C`.

Uji integrasi dan analisis:

```powershell
python -m unittest discover -s tests -v
```

## Menjalankan dengan Docker Compose (PowerShell)

Pilih port host yang tersedia, misalnya:

```powershell
Set-Location "E:\Semester 7\PPW\ppw_final"
$env:PORT = "5000"
docker compose up --build
```

Buka `http://localhost:$env:PORT`. Port di dalam container tetap `5000`; ubah nilai `PORT` sesuai pembagian port mahasiswa. Hentikan dengan `Ctrl+C`, lalu jalankan `docker compose down`.

Compose menjalankan satu service aplikasi. Gunicorn melayani Flask pada `0.0.0.0:5000` dengan satu worker agar state crawler berbasis memori konsisten.

## Dataset dan PDF

File data tabular dan hasil ekstraksi yang sudah ada disertakan pada `modules/kositasi/data`. Sumber berisi 336 PDF dengan ukuran total sekitar 672,833,902 byte (641.8 MiB). Tidak ditemukan informasi lisensi/izin redistribusi untuk PDF di folder sumber, sehingga PDF tidak disalin ke project dan dikecualikan dari Git serta Docker.

Hasil ekstraksi referensi yang sudah ada tetap tersedia. Aplikasi tidak melakukan ekstraksi ulang secara otomatis. Tombol ekstraksi manual baru aktif jika PDF sudah ditempatkan pada `modules/kositasi/data/pdf` dan pengguna berhak memakainya; file PDF diabaikan Git dan Docker. Compose me-mount folder tersebut secara read-only ke container untuk ekstraksi manual tanpa memasukkan PDF ke image. Bila tidak ada PDF, hasil CSV yang telah tersedia tidak akan ditimpa.

Sebelum mempublikasikan repository, verifikasi juga hak distribusi dataset tabular/metadata dari sumbernya.

## Batas crawling dan keamanan

Crawler hanya menerima HTTP(S), menolak localhost/IP privat/jaringan internal, memeriksa kembali seluruh redirect, dan mengikat koneksi ke alamat IP publik yang telah diverifikasi untuk mencegah DNS rebinding. Proxy lingkungan tidak digunakan. `robots.txt` dihormati. Halaman yang gagal diakses, termasuk respons HTTP non-200 dan kegagalan SSL, dilewati dan dilaporkan sebagai peringatan; ranking tetap dihitung dari graf yang terbentuk. Kedalaman maksimum adalah 4, maksimum 50 halaman, batas 100 node graf, konten HTML 2 MiB per halaman, timeout request 30 detik, dan jeda ant halaman.

## Repository

Folder ini adalah satu root project yang siap dipakai sebagai satu repository. Tidak ada perubahan pada dua project sumber. Repository GitHub belum dibuat atau di-push; lakukan publikasi setelah data dan izin redistribusi ditinjau dan mendapat persetujuan.
