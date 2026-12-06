# Exam Flashcard

Ubah PDF soal dan kunci jawaban menjadi latihan flashcard serta tryout berwaktu. Simpan paket, progres, dan hasil ujian untuk melanjutkan belajar dari browser.

Aplikasi ini dapat digunakan untuk kumpulan soal pilihan ganda A–E dari sekolah, kuliah, dan ujian sertifikasi. Antarmuka berbahasa Indonesia dan dapat dibuka melalui browser Android.

## Fitur

- Impor pasangan PDF soal dan kunci jawaban, atau paket JSON hasil ekspor.
- Soal tampil sebagai gambar untuk mempertahankan rumus, tabel, dan diagram.
- Isi soal lintas halaman disambung sampai awal nomor berikutnya.
- Flashcard dengan buka kunci, acak urutan, layar penuh, salin gambar, dan progres tersimpan.
- Tryout dengan timer opsional, penyimpanan jawaban, dan nilai akhir.
- Template durasi ujian yang bisa dipakai kembali.
- Riwayat percobaan dan review hasil melalui flashcard.
- Ekspor paket JSON untuk arsip atau pemindahan antarprofil.
- Paket demo berisi 30 soal aritmetika buatan sendiri.

## Status proyek

Versi saat ini menjalankan server Python lokal dan menyimpan data dalam SQLite. Profil pengguna dikenali melalui cookie browser. Akun, login, dan sinkronisasi lintas perangkat masih memerlukan pengembangan.

Untuk peluncuran publik, backend perlu disesuaikan dengan layanan hosting, autentikasi, HTTPS, dan pengelolaan penyimpanan. Server saat ini membatasi alamat Host dan Origin ke alamat lokal atau LAN. GitHub menyimpan kode sumber. GitHub Pages hanya melayani berkas statis sehingga backend, tryout, dan riwayat persisten memerlukan server tersendiri.

## Persyaratan

- Python 3.10 atau lebih baru.
- PyMuPDF sesuai requirements.txt.
- Browser modern.
- Internet saat instalasi dependensi pertama.

## Menjalankan di Windows

Klik dua kali mulai.bat dari folder proyek. Peluncur memasang dependensi bila diperlukan dan membuka http://127.0.0.1:8765.

Untuk instalasi terisolasi, jalankan dari PowerShell di folder proyek:

~~~powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
~~~

Tekan Ctrl+C di terminal untuk menghentikan server. Jalankan perintah terakhir untuk melanjutkan pada kesempatan berikutnya.

## Menjalankan di macOS atau Linux

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py
~~~

Alternatif peluncur tersedia melalui sh mulai.sh.

## Membuka dari Android

1. Hubungkan komputer dan ponsel ke Wi-Fi yang sama.
2. Jalankan mulai-android.bat pada Windows.
3. Buka alamat yang tercetak di terminal melalui browser ponsel.
4. Biarkan komputer dan server berjalan selama latihan.

Melalui terminal dengan lingkungan virtual Windows:

~~~powershell
.\.venv\Scripts\python.exe server.py --lan
~~~

Jika komputer memiliki beberapa adaptor jaringan, tentukan IP Wi-Fi-nya:

~~~powershell
.\.venv\Scripts\python.exe server.py --lan 192.168.1.10
~~~

Sesuaikan IP dengan komputer sendiri. Ponsel memakai profil browser tersendiri. Ekspor dan impor paket JSON untuk memindahkan soal dari komputer ke ponsel.

## Alur penggunaan

1. Pilih Unggah soal lalu masukkan PDF soal dan PDF kunci.
2. Periksa jumlah soal dan kunci yang terdeteksi. Perbaiki kunci yang belum terbaca.
3. Pilih Flashcard untuk belajar, atau Tryout untuk mengerjakan ujian.
4. Atur timer secara manual atau pilih template durasi.
5. Selesaikan tryout untuk melihat nilai, lalu pilih Review dengan flashcard.

Nilai tryout dihitung sebagai 100 × jumlah benar ÷ jumlah soal berkunci. Jawaban kosong pada soal berkunci bernilai nol. Soal tanpa kunci dikecualikan. Sesi memerlukan setidaknya satu kunci.

Timer mengikuti batas waktu yang disimpan server. Menutup tab atau memulai ulang server tetap mempertahankan tenggat dan jawaban terakhir yang berhasil tersimpan.

## Format dan batas impor

- PDF soal harus memiliki teks yang dapat diseleksi dan nomor soal berurutan.
- Kunci jawaban menggunakan nomor soal dan huruf A–E.
- Unggahan gabungan dibatasi 35 MiB, maksimal 500 halaman per PDF dan 300 soal.
- PDF hasil pemindaian memerlukan OCR sebelum impor. Halaman lanjutan berupa gambar dapat ikut dirender setelah nomor soal terdeteksi dari teks.
- Paket gambar dibatasi 24 MiB sebelum pengodean base64.
- Tata letak PDF yang berbeda dapat memengaruhi deteksi. Periksa hasil impor, terutama soal lintas halaman dan dokumen dengan kolom atau lampiran.
- Sistem saat ini memakai satu kunci benar per soal. Bobot per pilihan, subtes, dan ambang kelulusan khusus CPNS perlu pengembangan.
- PDF sumber tidak disimpan. Untuk memperbaiki paket lama yang terpotong, impor kembali PDF aslinya.

## Penyimpanan dan pencadangan

Paket, gambar soal, progres, template, jawaban, dan nilai tersimpan di data/exam.sqlite3. Folder data dibuat otomatis.

Hentikan server sebelum menyalin folder data sebagai cadangan. Cookie browser menghubungkan profil dengan koleksinya. Gunakan browser, profil, dan alamat yang sama untuk mengakses riwayat. Menghapus cookie atau memakai mode privat dapat memutus akses ke koleksi sebelumnya.

Lokasi database dapat diubah menggunakan variabel lingkungan EXAM_FLASHCARD_DB.

File .gitignore mengecualikan database, folder data, lingkungan virtual, cache Python, berkas rahasia, dan dokumen soal lokal. Simpan PDF pribadi dalam folder uploads atau private, serta paket ekspor di exports.

## Struktur proyek

~~~text
exam-flashcard/
├── backend/
│   ├── library.py           # Koleksi dan progres dalam SQLite
│   ├── pdf_import.py        # Ekstraksi serta penyambungan gambar soal
│   └── tryouts.py           # Sesi, timer, nilai, dan template ujian
├── frontend/               # JavaScript, CSS, gambar, dan demo bawaan
├── tests/                  # Regresi tryout dan soal lintas halaman
├── index.html              # Antarmuka aplikasi
├── server.py               # Server HTTP dan rute API lokal
├── requirements.txt
├── mulai.bat
├── mulai-android.bat
├── mulai.sh
└── CARA_PAKAI.txt           # Panduan penggunaan lebih lengkap
~~~

## Pengujian

Dari folder proyek setelah dependensi terpasang:

~~~sh
python -B -m unittest discover -s tests -v
~~~

Tes menggunakan database sementara dan mencakup penyimpanan tryout, tenggat waktu, konflik progres, penilaian, template, serta penyambungan soal lintas halaman.

## Pemecahan masalah

- Port sedang dipakai — gunakan python server.py --port 8766.
- Ponsel gagal tersambung — periksa alamat IP, Wi-Fi, dan izin jaringan privat pada firewall.
- Soal atau kunci gagal terbaca — pastikan PDF berupa teks yang dapat diseleksi serta penomorannya sesuai.
- Koleksi tidak terlihat — pastikan browser, profil, dan alamat server sama dengan sesi sebelumnya.
- Salin gambar gagal — gunakan unduh gambar. Akses clipboard dapat dibatasi browser, terutama pada HTTP melalui LAN.

## Materi dan lisensi

Gunakan serta bagikan materi soal sesuai hak dan izin pemiliknya. Demo aritmetika dibuat untuk proyek ini. Aset ilustrasi lokal study.webp berasal dari gambar yang dibuat selama pengembangan.

Lisensi kode proyek belum ditentukan oleh pemilik. File LICENSE dapat ditambahkan setelah pemilik memilih ketentuan distribusinya.
