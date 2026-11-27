# docx2moodle desktop

Aplikasi desktop untuk docx2moodle: jendela Tauri yang membungkus server Python yang sama dengan web app. Pengguna tidak perlu memasang Python, Rust, atau Node. Cukup install aplikasinya.

## Cara kerjanya

1. Aplikasi membuka jendela "Starting…".
2. Server Python (`webapp/server.py`, sudah dikemas PyInstaller) dijalankan dari dalam aplikasi pada port acak, dengan `--desktop`.
3. Aplikasi membaca alamat yang dicetak server, lalu mengarahkan jendela ke sana.
4. Saat aplikasi ditutup, atau crash, server ikut berhenti, karena server berhenti begitu stdin-nya tertutup.

Perbedaan mode desktop dengan web app:

- **Data** disimpan di folder data aplikasi, bukan di `webapp/data/`:
  - macOS: `~/Library/Application Support/com.docx2moodle.desktop/app.db`
  - Windows: `%APPDATA%\com.docx2moodle.desktop\app.db`
  - Linux: `~/.local/share/com.docx2moodle.desktop/app.db`
- **Download XML** dan **file sample** langsung disimpan ke folder **Downloads**. Jendela aplikasi tidak bisa mengunduh seperti browser. Kalau nama file sudah ada, nama baru diberi akhiran `(2)`, `(3)`, dan seterusnya.

## Build di komputer sendiri

Yang dibutuhkan: Python 3.10+, Node 20+, Rust (lewat [rustup](https://rustup.rs)), dan alat build OS (Xcode Command Line Tools di macOS, Visual Studio Build Tools di Windows, paket `libwebkit2gtk-4.1-dev` dan kawan-kawan di Linux).

Dari folder `desktop/`:

```bash
python3 -m venv .venv
.venv/bin/pip install pyinstaller pillow   # pillow hanya untuk make_icon.py
npm install

.venv/bin/python build_sidecar.py          # mengemas server ke src-tauri/server/
npx tauri build                            # hasilnya di src-tauri/target/release/bundle/
```

Hasil build:

| OS | File |
|---|---|
| macOS | `bundle/macos/docx2moodle.app`, `bundle/dmg/docx2moodle_1.0.0_aarch64.dmg` |
| Windows | `bundle/msi/*.msi`, `bundle/nsis/*-setup.exe` |
| Linux | `bundle/appimage/*.AppImage`, `bundle/deb/*.deb` |

Jalankan `build_sidecar.py` lagi setiap kali kode di `engine/` atau `webapp/` berubah.

## Build untuk semua OS lewat GitHub

PyInstaller tidak bisa mem-build untuk OS lain, jadi tiap OS di-build di mesinnya sendiri oleh GitHub Actions (`.github/workflows/desktop.yml`). Langkahnya:

1. Taruh proyek ini di repositori GitHub.
2. Buka tab **Actions**, pilih **Desktop app**, lalu **Run workflow**. Bisa juga dengan push tag seperti `v1.0.0`.
3. Setelah selesai, unduh installer dari bagian **Artifacts** di halaman run tersebut.

Mac Intel belum ikut di-build. Runner `macos-latest` hanya menghasilkan versi Apple silicon.

## Saat membagikan aplikasi

Build ini belum ditandatangani (code signing), jadi saat pertama dibuka:

- **macOS:** muncul pesan bahwa aplikasi dari pengembang yang tidak dikenal. Klik kanan aplikasinya, pilih **Open**, lalu **Open** lagi. Ini hanya perlu sekali.
- **Windows:** muncul "Windows protected your PC". Klik **More info**, lalu **Run anyway**.
- **Linux:** untuk AppImage, beri izin jalan dulu (`chmod +x`, atau klik kanan → Properties → izinkan dijalankan sebagai program).

Untuk menghilangkan peringatan ini perlu sertifikat: Apple Developer Program untuk macOS, dan sertifikat code signing untuk Windows.

## Mengganti ikon

```bash
.venv/bin/python make_icon.py
npx tauri icon icon-source.png -o src-tauri/icons
```
