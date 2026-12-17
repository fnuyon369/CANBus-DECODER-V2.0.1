# Changelog

## V2.0.1 (revisi QA)
- **DBC default = `Combined_BMS_VCU_CAN_Protocol.dbc`** (30 pesan): BMS Bestway (23–28 sel) + BMS V2 + VCU/INV/METER/CHG. Semua pesan DBC lama dan V2.0 ada di dalamnya dengan ID yang sama. Bila dua jenis BMS aktif di log yang sama, muncul peringatan (nama sel/suhu sama) alih-alih tercampur diam-diam.
- **Ukuran jendela mengikuti layar perangkat**: ukuran awal dipangkas ke area kerja layar (tanpa taskbar), ukuran minimum juga, dan layar kecil (< 1300×760) langsung dibuka maksimal. Dipindah ke monitor lain: ukuran dibatasi ke monitor itu. Area utama memakai bar gulir sebagai pengaman, bukan memotong.
- **Tata letak padat**: kartu Kecepatan/SOC/Daya dan KPI diperkecil (font dan margin), checklist data 2 baris, label kursor pindah ke header grafik. Sisa tinggi layar seluruhnya untuk grafik (di 1920×1040 grafik ±540 px, di 1366×728 ±230 px).
- **Panel tegangan sel diperkecil seperti V1.1** (tinggi ±118 px) dengan kartu *Ringkasan sel di kursor* (terendah/tertinggi/rata-rata/selisih) di sebelahnya.
- **Panel "Pesan DBC belum masuk" dihapus**; ruangnya untuk **Peristiwa**. Kartu peristiwa kini berbasis layout (tinggi mengikuti isi, font 11 px) sehingga tidak terpotong atau saling menimpa.
- Nama kartu KPI mengikuti revisi pengguna: *Voltage Diff Cell, Max Battery Temp, VCU InverterTemp, BLDC Motor Temp, Distance Trip*.
- Tes baru: `tests/test_layout.py` (tidak ada widget bertumpuk/terpotong pada 5 ukuran layar, jendela muat di layar), `tests/test_combined.py` (DBC gabungan + log campuran BMS Bestway & kendaraan).

## V2.0.0
Dasar: V1.1. Dukungan penuh untuk DBC `API_CAN_Protocol_R1_VCU_0x05_Latest.dbc` (BMS + INV + METER + CHG); DBC lama tetap bekerja.

**Tampilan**
- Panel **Peristiwa** pindah ke sidebar kiri (klik untuk lompat ke titik itu di grafik); grafik dan panel sel kini selebar jendela.
- Arus **negatif = Discharge**, **positif = Charge / Regen**. Peristiwa menampilkan *Discharge maks* (minus terjauh dari nol) dan *Charge / Regen maks* (plus tertinggi) beserta waktunya.
- Baris chip status (motor terkunci, rem, side stand, mode hemat, limp home, charging) + ringkasan peringatan error.
- Kartu utama: kecepatan + gigi (P/R/N/D) + mode, SOC (+SOH, Vpack, siklus), daya + arus (Discharge/Charge).
- Kartu Batas Arus diganti **Jarak trip** (dari start rekaman sampai kursor) dan Odo.
- Tab baru: **Sel & suhu**, **Kontrol** (baca-saja), **Info pack** (model/serial ASCII dari pesan BMS). Tab Celah dan ID mentah tetap.
- Sidebar: daftar **pesan DBC yang belum muncul** di log.
- Grafik: 13 data dipilih (maks. 3), tambahan Speed, Diff Voltage, Inverter, Motor, RPM. Data yang tidak ada di DBC otomatis dinonaktifkan.
- Tombol **Pengaturan…**: rasio gigi, sidewall ban, pelek default, odometer awal.

**Data**
- Alias sinyal (`signals.ALIASES`): `BatterySOC`→`soc`, `BatteryCurrent`→`totalCurrent`, `MeasuredPackVoltage`→`totalVoltage`, dst. `CellVoltage_N` (V) dikonversi ke mV; `BatteryTempN`→`temp_N`.
- Kecepatan dari `MeterSpeedKmh`, atau dihitung dari RPM + pelek + rasio gigi. Jarak trip = integral kecepatan (tidak melewati celah data).
- Remain Cap / FullCharge diturunkan dari SOC/SOH × `DesignPackCapacity` bila tidak ada di DBC.
- Penggabungan antar-pesan memakai toleransi mengikuti periode kirim pesan (pesan 250 ms tidak lagi kosong akibat selisih fase).
- Parser DBC membaca `VAL_` (arti nilai). Pesan string ASCII tidak masuk tabel lebar.
- Bila pesan sel hilang/ID-nya tidak cocok (sel tidak berurutan), selisih tegangan **tidak dihitung** dan muncul peringatan, bukan angka yang menyesatkan.

**Lain-lain**
- Tes baru (`tests/test_v2.py`, GUI diperluas) dengan data sintetis DBC V2.0; tes DBC lama tetap lulus.
- Workflow: selftest .exe kini wajib melaporkan `SELFTEST OK`; paket bernama `CANBus Reader V2.0-windows-x64.zip`.
