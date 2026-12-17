# CANBus Reader V2.0 (BMS Analyzer)

Aplikasi desktop Windows untuk menganalisis log **CAN Recorder (CSV)** dari BMS, inverter, dan meter: membaca file besar,
mendekode dengan **DBC**, menampilkan **dashboard + grafik waktu** (pilih maks. 3 data), dan **ekspor ke Excel/CSV**.
Ringkasan perubahan dari V1.1 ada di [CHANGELOG.md](CHANGELOG.md).

## Fitur
- Buka satu atau beberapa file CSV (atau seret ke jendela). File yang bersambung (Index menyambung, jeda < 5 dtk) otomatis digabung jadi satu rekaman.
- Decode memakai `definitions/Combined_BMS_VCU_CAN_Protocol.dbc` (default; BMS Bestway + BMS V2 + VCU/INV/METER/CHG). DBC `API_CAN_Protocol_R1_VCU_0x05_Latest.dbc` dan `bms_batt_pack.dbc` tetap ada dan didukung; ganti lewat **Muat DBC…**.
- Ukuran jendela mengikuti layar perangkat (tidak melebihi area kerja layar; layar kecil dibuka maksimal).
- Dashboard: kecepatan + gigi, SOC/SOH/Vpack, daya + arus, selisih tegangan sel, suhu baterai/inverter/motor, **jarak trip**, chip status & peringatan error.
- **Peristiwa** (sidebar kiri, klik untuk lompat ke grafik): arus **negatif = Discharge**, **positif = Charge / Regen**; ditampilkan *Discharge maks* (minus terjauh dari nol) dan *Charge / Regen maks*.
- Grafik: checklist **Vpack, Current, Power, Remain Cap, FullCharge, SOC, SOH, Temperature Max, Speed, Diff Voltage, Inverter, Motor, RPM**, **maksimal 3 centang** (yang tidak ada di DBC dinonaktifkan).
  Tiap data punya sumbu Y sendiri (angka dan satuan tampil), sumbu X = waktu. Timeframe: Semua / 1 jam / 15 mnt / 5 mnt + geser.
  Kursor menampilkan nilai tiap data, semua kartu, dan tegangan sel (23 pada DBC lama, 24 pada V2.0).
- Celah waktu (> 5 detik) ditandai dan garis tidak disambung.
- Tab **Sel & suhu**, **Kontrol** (baca-saja), **Info pack**, **Celah**, dan **ID mentah** (ID CAN yang belum ada di DBC tetap tercatat, belum didekode).
- Ekspor `.xlsx` (Ringkasan + Hasil Decode + Statistik ID) atau `.csv`.

## Menjalankan dari source (Windows / Python 3.10+)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run_app.py                 # atau: python run_app.py "C:\data\file1.csv" "C:\data\file2.csv"
```
Uji dari baris perintah tanpa GUI: `python -m bms_analyzer.cli info FILE.csv --dbc definitions/bms_batt_pack.dbc`

## Tes
```powershell
pip install -r requirements-dev.txt
python -m pytest -q                       # memakai data CSV sintetis, tidak perlu file asli
$env:BMS_SAMPLE_DIR="C:\data"; python -m pytest -q   # opsional: ikut uji file asli 2025_11_22_*.csv
```
`python run_app.py --selftest` memuat data sintetis dan membangun jendela, dipakai CI untuk memastikan .exe bisa jalan.

## Build .exe di komputer sendiri
```powershell
pip install -r requirements-build.txt
pyinstaller BMSAnalyzer.spec --noconfirm --clean
# hasil: dist\BMSAnalyzer\BMSAnalyzer.exe  (folder lengkap, jalankan dari dalam folder itu)
# satu file saja: $env:BMS_ONEFILE="1"; pyinstaller BMSAnalyzer.spec --noconfirm --clean
```

## Build otomatis di GitHub
1. Buat repository baru di GitHub, lalu dari folder proyek ini:
   ```bash
   git init && git add . && git commit -m "CANBus Reader V2.0"
   git branch -M main
   git remote add origin https://github.com/<akun>/<repo>.git
   git push -u origin main
   ```
2. Tab **Actions** otomatis menjalankan `.github/workflows/main.yml`: **test** -> **build** (PyInstaller di `windows-latest`) -> selftest .exe -> ZIP.
   ZIP ada di bagian **Artifacts** pada halaman run (nama `CANBus Reader V2.0-windows-x64`).
3. Rilis publik: beri tag, GitHub membuat Release berisi ZIP otomatis.
   ```bash
   git tag v2.0.0 && git push origin v2.0.0
   ```
4. Build manual tanpa commit: Actions -> *Build Windows EXE* -> **Run workflow**.

Catatan: .exe belum ditandatangani digital, jadi Windows SmartScreen/antivirus bisa memberi peringatan ("More info" -> "Run anyway").
Untuk distribusi luas, tambahkan code signing.

## Struktur
```
bms_analyzer/        dbc.py (parser DBC + decoder) · recorder_csv.py (baca CSV, gabung file) · dataset.py (decode, tabel per siklus)
                     signals.py (penamaan acuan) · analysis.py (peristiwa, info pack) · settings.py · exporter.py · sample.py (data sintetis V1 & V2)
bms_analyzer/gui/    main_window.py · chart.py (grafik multi-sumbu) · widgets.py · dialogs.py · theme.py · worker.py · app.py
definitions/         Combined_BMS_VCU_CAN_Protocol.dbc (default) · API_CAN_Protocol_R1_VCU_0x05_Latest.dbc · bms_batt_pack.dbc
tests/  tools/  assets/  .github/workflows/  BMSAnalyzer.spec  run_app.py
```

## Aturan decode yang dipegang
- ID DBC di-mask `0x1FFFFFFF`; tanggal dari nama file, jam dari kolom System Time.
- DLC di log bisa lebih pendek dari DBC: sinyal yang tidak ada menjadi kosong (bukan 0).
- **Alias sinyal** (`signals.ALIASES`) memetakan nama DBC mana pun ke kolom acuan aplikasi; tambahkan nama baru di sana bila DBC berganti.
- Tegangan sel DBC V2.0 (`CellVoltage_N`, volt) dikonversi ke mV. Selisih tegangan sel dan suhu dihitung aplikasi.
  Bila nomor sel yang muncul tidak berurutan (mis. satu pesan sel tidak ada di log), statistik sel **tidak** dihitung dan peringatan ditampilkan.
- Konvensi arus: **negatif = discharge**, **positif = charge / regen**; **Power = Vpack × Current** mengikuti tanda arus.
- Kecepatan: `MeterSpeedKmh` bila ada; jika tidak, `RPM / rasio_gigi × keliling_roda` (pelek, sidewall, rasio gigi di **Pengaturan…**).
  Jarak trip = integral kecepatan sejak awal rekaman (tidak melewati celah data). DBC tidak punya odometer: Odo = odometer awal (Pengaturan) + trip.

## Catatan DBC gabungan / V2.0
- Nama sel dan suhu dari BMS Bestway (`cell1…`, `tempSensing1…`) dan BMS V2 (`CellVoltage_N`, `BatteryTempN`) dinormalisasi ke kolom yang sama (`cell_NN`, `temp_N`). Normalnya hanya satu jenis BMS di bus; bila keduanya muncul, aplikasi memberi peringatan.
- Resolusi tegangan sel hanya **10 mV** (8-bit, faktor 0,01 V) dan `MeasuredPackVoltage` 0,5 V, jadi selisih tegangan tampil kelipatan 10 mV (V1.1: 1 mV). Aplikasi menampilkan catatan ini di tab *Sel & suhu*.
- `BMS_Cell_Voltages_1_8` memakai ID `0x0A080912` (2315782418), sedangkan ID BMS lain berurutan `0x0A0109xx`; kemungkinan seharusnya `0x0A010912`. Bila log tidak memuat ID itu, pesan muncul di *Pesan DBC belum masuk* dan selisih tegangan tidak dihitung.

## Belum selesai / catatan
- Frame di luar DBC tetap tercatat di tab **ID mentah** (belum didekode).
- **Live CAN USB** (tombol sudah ada, nonaktif): rencana pakai `python-can` (`requirements-live.txt`) dengan sumber data baru yang memakai decoder yang sama.
