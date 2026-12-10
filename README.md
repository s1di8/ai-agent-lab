# ai-agent-lab

QR Agent — agen AI buat proyek
[qr-photo-consistency](https://github.com/s1di8/qr-photo-consistency).
Otak chat-nya Gemini 1.5 Flash, tangannya dua tool QR: `sign`
(tandatangani foto) dan `cek` (verifikasi foto + QR-nya).

Dulu repo ini cuma eksperimen agent Gemini kecil. Sekarang agentnya
bisa sign + cek foto beneran, dan menjelaskan vonisnya dengan bahasa
Indonesia yang polos.

## Yang bisa dilakukan agent

- **`sign foto.jpg`** — bikin QR V2.3 yang ditandatangani (Ed25519)
  buat sebuah foto, simpan QR-nya sebagai `<nama>.qr.png` di sebelah
  foto, lalu langsung verifikasi pasangan itu.
- **`cek foto.jpg qr.txt|qr.png|teks-QR`** — verifikasi foto + QR.
  Hasilnya selalu dua sumbu: integritas (`REAL` / `FAKE` /
  `UNCERTAIN`) + asal (`REAL PHOTO` / `AI-GENERATED` / `UNCERTAIN`),
  plus perangkat, waktu foto, dan keyakinan detektor. `REAL` saja
  tidak pernah berarti "foto asli" — itu cuma berarti tidak diubah.
- **`tanya "..."`** — tanya bebas ke Gemini (butuh `GOOGLE_API_KEY`).
  Kalau key belum ada, agent jalan dalam mode offline: tool QR tetap
  bisa dipakai, cuma chat-nya yang mati.

## Cara pakai

```bash
# 1. Key Gemini (opsional — tanpa ini mode offline, tool QR tetap jalan)
cp .env.example .env   # lalu isi GOOGLE_API_KEY
# .env tidak pernah di-commit (lihat .gitignore)

# 2. Jalankan dengan venv yang sama dengan proyek QR
~/.venv-qr/bin/python agent.py                 # demo: sign + cek foto contoh
~/.venv-qr/bin/python agent.py sign foto.jpg   # tandatangani satu foto
~/.venv-qr/bin/python agent.py cek foto.jpg foto.qr.txt
~/.venv-qr/bin/python agent.py tanya "apa itu airdrop crypto?"
```

Tool QR langsung impor modul `qr-photo-consistency` dari folder lokal
(`QR_PROJECT_DIR`, default `~/workspace/qr-photo-consistency`) —
bukan lewat server HTTP dan bukan dari HP. Tidak ada endpoint publik
di sini; semuanya jalan lokal.

## Demo

`python agent.py` tanpa argumen menjalankan:

1. Sign foto asli (jalan Bogor, narzo 50 5G) → `REAL • REAL PHOTO`.
2. Cek foto AI (cafe-man) pakai QR yang sudah ada.
3. Cek foto yang di-crop 70% pakai QR aslinya → `FAKE`.
4. Minta Gemini menjelaskan hasil pertama (dilewati kalau offline).

## Catatan

- **Key demo.** Signing memakai keypair demo proyek QR
  (`demo/demo_private.pem`), key sekali pakai buat demo. Jangan
  dipakai buat produksi.
- **Model AI.** Deteksi AI memuat model ViT (~330 MB + ~340 MB model
  wajah, cache di `~/.cache/huggingface`) saat pertama dipakai;
  panggilan berikutnya butuh beberapa detik di CPU.
- **google-generativeai sudah deprecated** upstream (disarankan pindah
  ke `google.genai`). Repo ini tetap memakainya supaya sama dengan
  eksperimen awal; pindah paket adalah tugas nanti.
- **Tidak ada rahasia di repo ini.** `GOOGLE_API_KEY` dibaca dari
  `.env` dan `.env` masuk `.gitignore`. Jangan pernah commit `.env`.

## Files

- `agent.py` : QR agent (Gemini + tool sign/cek, CLI bahasa Indonesia)
- `requirements.txt` : google-generativeai, python-dotenv
