# docx2moodle

Mengubah file soal Word (.docx) menjadi Moodle XML. Upload file-nya, periksa dan perbaiki soal di browser, lalu unduh XML-nya untuk diimpor ke bank soal Moodle.

## Yang dibutuhkan

- **Python 3.10 atau lebih baru.** Cek dengan `python3 --version`.
- **Tidak perlu `pip install`, tidak ada langkah build.** Semuanya memakai library bawaan Python.
- **Tidak perlu koneksi internet.** Rumus (MathJax 3.2.2) dan font (Plus Jakarta Sans) sudah disertakan di `webapp/static/`, jadi aplikasi berjalan penuh secara offline.

## Menjalankan web app

Dari folder proyek ini:

```bash
python3 webapp/server.py
```

Buka **http://127.0.0.1:8000** di browser. Untuk mematikan server, tekan **Ctrl+C** di terminal.

Pilihan tambahan:

```bash
python3 webapp/server.py --port 9000              # pakai port lain
python3 webapp/server.py --data /path/ke/folder   # simpan database di tempat lain
```

### Data

- **Lokasi:** semua konversi, soal, dan gambar tersimpan di satu file SQLite, `webapp/data/app.db`. Folder `data/` dibuat otomatis.
- **Mulai dari kosong:** matikan server, lalu hapus `webapp/data/app.db`.
- **Backup:** salin file `app.db` saat server mati.

### Penting: belum ada login

Siapa pun yang bisa membuka alamat server bisa melihat, mengubah, dan menghapus semua konversi. Karena itu server hanya mendengarkan di `127.0.0.1`, jadi hanya bisa dibuka dari komputer yang sama.

Jangan jalankan dengan `--host 0.0.0.0` di jaringan bersama atau di internet sebelum ada login.

## Cara pakai

1. **Upload.** Di halaman utama, seret file .docx ke kotak upload atau klik untuk memilih file (maksimal 25 MB). Kategori bank soal boleh diisi atau dikosongkan.
2. **Review.** Setelah status **Ready**, klik **Review**.
   - Soal dengan titik merah akan ditolak Moodle.
   - Soal dengan titik oranye perlu dicek, misalnya ada gambar yang tidak bisa tampil.
   - Filter **Needs attention** menampilkan soal-soal itu saja.
3. **Perbaiki** langsung di editor. Perubahan tersimpan otomatis.
   - Ganti tipe soal, opsi, dan feedback.
   - Klik huruf opsi untuk menandai jawaban benar.
   - Tombol gambar di toolbar menambah atau mengganti gambar. Klik gambarnya dulu untuk menggantinya. Gambar juga bisa di-paste atau di-drag ke kotak teks.
4. **Unduh.** Klik **Download Moodle XML**. Kalau masih ada soal bermasalah, unduhan ditahan dan aplikasi menunjukkan soal mana yang harus diperbaiki atau dikeluarkan dari ekspor.
5. **Impor ke Moodle.** Buka kursus, lalu **Question bank → Import**, pilih **Moodle XML format**, dan upload file-nya. Soal *ordering* butuh Moodle 4.4 atau lebih baru; di versi lama, plugin "Ordering" harus dipasang dulu.

Cara menulis soal di Word dijelaskan di dua halaman di dalam aplikasi: **Question types** (`/question-types.html`) menjelaskan tiap tipe soal, apa yang dikerjakan siswa, dan cara menulisnya, termasuk *select missing words*, *drag and drop*, dan *ordering*; **Formatting guide** (`/guide.html`) menjelaskan aturan tata letak umum. File contoh yang memakai semua format bisa diunduh dari halaman itu.

## Aplikasi desktop

Versi desktop (Windows, macOS, Linux) membungkus web app ini dalam jendela aplikasi biasa, jadi pengguna tidak perlu memasang Python. Cara build dan membagikannya ada di [`desktop/README.md`](desktop/README.md).

## Tanpa web app: lewat terminal

Engine-nya bisa dipakai langsung untuk mengubah satu file:

```bash
cd engine
python3 -m docx2moodle soal.docx                        # menulis soal.xml
python3 -m docx2moodle soal.docx -o hasil.xml --category "Kelas 9/IPA"
python3 -m docx2moodle soal.docx --json soal.json       # juga simpan hasil parsing sebagai JSON
```

Jalur ini tidak punya pengecekan sebelum ekspor seperti di web app. Baca peringatan yang tercetak di terminal.

## Menjalankan test

```bash
cd engine && python3 -m unittest discover -s tests
cd webapp && python3 -m unittest discover -s tests
```

Untuk membuat ulang file contoh: `python3 engine/examples/make_sample.py`.

## Isi folder

| folder | isi |
| --- | --- |
| `engine/` | pengubah .docx → Moodle XML (`docx2moodle`), test-nya, dan file contoh. Detail di `engine/README.md`. |
| `webapp/` | server web, database, dan tampilan browser. Daftar API ada di `webapp/README.md`. |
| `replica/` | catatan riset: peta fitur (`recon.md`) dan matriks fitur (`features.csv`) |

## Kalau ada masalah

- **`Address already in use`:** port 8000 sedang dipakai program lain. Jalankan dengan `--port 8001`.
- **`python3: command not found`:**
  - Windows: pakai `py webapp/server.py`.
  - Kalau Python belum terpasang, pasang dari python.org.
- **`SyntaxError` atau error tipe saat start:** versi Python di bawah 3.10. Perbarui Python.
- **Konversi gagal "not a .docx file":** buka file di Word, lalu simpan ulang sebagai *Word Document (.docx)*. File .doc lama dan file "web page" tidak bisa dibaca.
