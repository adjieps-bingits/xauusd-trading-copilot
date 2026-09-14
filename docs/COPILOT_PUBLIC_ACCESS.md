# Public access (Navacloud)

Streamlit binds **`0.0.0.0:8501`** + **password gate** (required).

## On VPS

```bat
cd %USERPROFILE%\Desktop\xauusd-trading-copilot
git pull
conda activate xauusd
set PYTHONPATH=src

REM set password (pick ONE)
set COPILOT_UI_PASSWORD=password-kuat-lo
REM OR: copy .streamlit\secrets.toml.example .streamlit\secrets.toml and edit

REM Windows Firewall — allow inbound 8501 (Admin CMD)
netsh advfirewall firewall add rule name="XAUUSD Copilot 8501" dir=in action=allow protocol=TCP localport=8501

python scripts\copilot_dashboard.py
REM or: scripts\copilot_run_public.cmd
```

## From phone / home PC

```text
http://IP_PUBLIC_NEVACLOUD:8501
```

Cek IP public VPS di panel Navacloud / `ipconfig`.

## Security

- Jangan commit `secrets.toml`
- Ganti password default
- Kalau panel Navacloud punya firewall cloud, buka port **8501** di sana juga
- MT5 + collector tetap jalan di VPS; UI hanya baca DB

## Trading Lab (halaman baru)

Sidebar **Trading Lab** di dashboard yang sama (`8501`). Kartu live, Daily Map, dan halaman lain tidak diganti. Tidak kirim order.

Pita histori **tidak ada di GitHub**. Tanpa folder `data\lab` halaman terbuka, tapi chart dan monitor kosong. Kalau mau angkanya di VPS, copy folder `data\lab` dari laptop (parquet), jangan di-commit.

## Optional: keep UI running

Biarkan jendela CMD terbuka, atau buat Windows Task Scheduler / NSSM service later.
