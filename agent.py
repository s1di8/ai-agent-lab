"""QR Agent — agen AI buat proyek qr-photo-consistency.

Dulu repo ini cuma eksperimen agent Gemini kecil. Sekarang agentnya
punya dua tool QR:

    sign  — tandatangani foto (bikin QR V2.3 + simpan QR PNG)
    cek   — verifikasi foto + QR-nya (dua sumbu: integritas + asal)

Otak chat-nya tetap Gemini 1.5 Flash (GOOGLE_API_KEY dari .env),
sama kayak eksperimen awal. Kalau key belum ada, agent tetap jalan
dalam mode offline: tool QR tetap bisa dipakai, cuma bagian chat
yang mati — jadi bagian QR-nya bisa dites tanpa key.

Tool QR di sini langsung impor modul qr-photo-consistency dari
folder lokal (bukan lewat server HTTP, bukan dari HP):
    QR_PROJECT_DIR (default: ~/workspace/qr-photo-consistency)

Jalankan dengan venv yang sama dengan proyek QR (google-generativeai
+ python-dotenv sudah terpasang di dalamnya):
    ~/.venv-qr/bin/python agent.py

Perintah:
    python agent.py                  demo: sign + cek foto contoh
    python agent.py sign foto.jpg    tandatangani satu foto
    python agent.py cek foto.jpg qr.txt|qr.png|teks-QR
    python agent.py tanya "..."      tanya ke Gemini (butuh key)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

QR_PROJECT_DIR = Path(os.environ.get(
    "QR_PROJECT_DIR",
    Path.home() / "workspace" / "qr-photo-consistency",
))

MODEL_ID = "gemini-1.5-flash"

_QR = None          # dict modul QR sekali ke-load
_QR_ERROR = None    # pesan error kalau modul QR gagal ke-load


def _load_qr() -> dict | None:
    """Impor modul qr-photo-consistency dari folder lokal.

    Mengembalikan dict berisi fungsi yang dibutuhkan, atau None
    (dengan pesan di _QR_ERROR) kalau folder/modulnya tidak ada.
    """
    global _QR, _QR_ERROR
    if _QR is not None or _QR_ERROR is not None:
        return _QR
    try:
        if str(QR_PROJECT_DIR) not in sys.path:
            sys.path.insert(0, str(QR_PROJECT_DIR))
        from ai_detect import origin_word  # noqa: F401
        from qr_scan import decode_qr_image
        from sign_qr import build_signed_qr, save_qr_png
        from verify_signed import verify
        _QR = {
            "origin_word": origin_word,
            "decode_qr_image": decode_qr_image,
            "build_signed_qr": build_signed_qr,
            "save_qr_png": save_qr_png,
            "verify": verify,
        }
    except Exception as exc:  # noqa: BLE001 - dilaporkan ke user, bukan crash
        _QR_ERROR = f"{type(exc).__name__}: {exc}"
    return _QR


def _demo_keypair():
    """Keypair demo proyek QR (demo_private.pem / demo_public.pem).

    Sama seperti demo/app.py dan demo/api.py: pakai file yang ada,
    bikin baru kalau belum ada. Ini key sekali pakai buat demo —
    jangan dipakai buat produksi.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    demo_dir = QR_PROJECT_DIR / "demo"
    private = demo_dir / "demo_private.pem"
    public = demo_dir / "demo_public.pem"
    if private.exists():
        key = serialization.load_pem_private_key(
            private.read_bytes(), password=None)
    else:
        key = Ed25519PrivateKey.generate()
        private.write_bytes(key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ))
        public.write_bytes(key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ))
    return key, public


def _public_key_candidates() -> list[Path]:
    """Kunci publik yang dicoba saat verifikasi, sesuai urutan.

    QR bisa ditandatangani kunci demo (demo/app.py, demo/api.py,
    agent ini) atau kunci utama repo (buat.py/cek.py) — kuncinya
    beda, jadi verifikasi harus mencoba semuanya, seperti cek.py.
    """
    return [
        QR_PROJECT_DIR / "demo" / "demo_public.pem",
        QR_PROJECT_DIR / "public.pem",
        QR_PROJECT_DIR / "demo-public.pem",
    ]


def _verify_dengan_kunci(foto: Path, qr_text: str):
    """Verifikasi dengan semua kunci publik yang ada.

    Mengembalikan (checked, kunci_yang_dipakai, cocok). Kunci
    dipakai kalau signaturenya cocok (alasan bukan
    "invalid signature"). Kalau tidak ada yang cocok, kembalikan
    hasil kunci pertama + cocok=False — QR-nya mungkin ditandatangani
    kunci lain, atau memang sudah diubah.
    """
    qr = _load_qr()
    kandidat = [p for p in _public_key_candidates() if p.exists()]
    hasil = []
    for pub in kandidat:
        checked = qr["verify"](foto, qr_text, pub)
        hasil.append((pub, checked))
        if "invalid signature" not in (checked.get("reason") or ""):
            return checked, pub, True
    if hasil:
        return hasil[0][1], hasil[0][0], False
    return None, None, False


def jelaskan_verdict(checked: dict) -> str:
    """Jelaskan hasil verifikasi dengan bahasa Indonesia yang polos.

    Selalu dua sumbu: integritas (apakah foto diubah) + asal
    (foto asli atau buatan AI). REAL saja tidak pernah cukup.
    """
    integrity = checked.get("integrity", "UNCERTAIN")
    origin = checked.get("origin") or {}
    origin_display = checked.get("origin_display") or "UNCERTAIN"
    label = origin.get("label", "UN")
    confidence = origin.get("confidence")
    method = origin.get("method", "?")
    p_ai = origin.get("p_ai")

    if integrity == "REAL":
        integritas = "Foto ini sama persis dengan yang ditandatangani (tidak diubah)."
    elif integrity == "FAKE":
        integritas = "Foto ini SUDAH DIUBAH setelah ditandatangani."
    elif integrity == "INVALID":
        integritas = "QR-nya bukan QR V2 yang valid."
    else:
        integritas = "Belum bisa dipastikan apakah foto ini diubah atau tidak."

    if label == "RL":
        asal = "foto asli dari kamera"
    elif label == "AI":
        asal = "dibuat AI"
    else:
        asal = "belum bisa dipastikan asal-usulnya"

    baris = [
        f"Vonis: {integrity} • {origin_display}",
        f"Integritas: {integritas}",
        f"Asal: {asal}",
    ]
    if confidence is not None:
        baris.append(f"Keyakinan detektor: {confidence:.0%} (metode {method})")
    if p_ai is not None:
        baris.append(f"Peluang AI menurut detektor: {p_ai:.0%}")
    device_qr = checked.get("device_qr")
    device_exif = checked.get("device_exif")
    if device_qr or device_exif:
        cocok = checked.get("device_match")
        ket = "cocok" if cocok else ("tidak cocok" if cocok is False else "?")
        baris.append(
            f"Perangkat: QR bilang {device_qr or '?'}, "
            f"EXIF bilang {device_exif or '?'} ({ket})")
    if checked.get("qr_datetime"):
        baris.append(f"Waktu foto: {checked['qr_datetime']}")
    if checked.get("reason"):
        baris.append(f"Alasan: {checked['reason']}")
    if checked.get("mismatch_reason"):
        baris.append(f"Catatan AI: {checked['mismatch_reason']}")
    if checked.get("key_status") not in (None, "unchecked"):
        baris.append(f"Status kunci: {checked['key_status']}")
    return "\n".join(baris)


def sign_foto(path_foto: str) -> dict | None:
    """Tool QR 1: tandatangani foto, simpan QR PNG di sebelahnya."""
    qr = _load_qr()
    if qr is None:
        print(f"Tool QR tidak bisa dipakai: {_QR_ERROR}")
        return None
    foto = Path(path_foto)
    if not foto.exists():
        print(f"Foto tidak ketemu: {foto}")
        return None
    key, public = _demo_keypair()
    info = qr["build_signed_qr"](foto, key)
    qr_png = foto.with_name(f"{foto.stem}.qr.png")
    qr["save_qr_png"](info["qr"], qr_png)
    checked = qr["verify"](foto, info["qr"], public)
    print(f"Foto: {foto}")
    print(f"QR disimpan: {qr_png}")
    print(f"QR (dipotong): {info['qr'][:80]}...")
    print(f"SHA-256: {info['sha256']}")
    print(f"Perangkat: {info['device']}")
    print(jelaskan_verdict(checked))
    return {"qr_text": info["qr"], "qr_png": str(qr_png), "checked": checked}


def cek_foto(path_foto: str, qr_arg: str) -> dict | None:
    """Tool QR 2: verifikasi foto + QR (teks, file .txt, atau gambar QR)."""
    qr = _load_qr()
    if qr is None:
        print(f"Tool QR tidak bisa dipakai: {_QR_ERROR}")
        return None
    foto = Path(path_foto)
    if not foto.exists():
        print(f"Foto tidak ketemu: {foto}")
        return None
    qr_text = qr_arg
    maybe_file = Path(qr_arg)
    if maybe_file.exists():
        if maybe_file.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            qr_text = qr["decode_qr_image"](maybe_file) or ""
            if not qr_text:
                print("QR tidak bisa dibaca dari gambar itu.")
                return None
        elif maybe_file.suffix.lower() == ".txt":
            qr_text = maybe_file.read_text().strip()
    if not qr_text:
        print("Kasih QR-nya: teks QR, file .txt, atau gambar QR (.png).")
        return None
    checked, kunci, cocok = _verify_dengan_kunci(foto, qr_text)
    if checked is None:
        print("Tidak ada kunci publik yang ketemu buat verifikasi.")
        return None
    print(f"Foto: {foto}")
    print(f"Kunci verifikasi: {kunci.name}")
    if not cocok:
        print("Catatan: tidak ada kunci publik yang cocok dengan QR ini — "
              "bisa jadi QR ditandatangani kunci lain, atau QR sudah diubah.")
    print(jelaskan_verdict(checked))
    return checked


def tanya_agent(pertanyaan: str, konteks: str | None = None):
    """Otak chat: tanya ke Gemini (butuh GOOGLE_API_KEY di .env).

    Kalau key tidak ada, kembalikan None supaya pemanggil bisa
    lanjut tanpa chat — tool QR tetap jalan.
    """
    from dotenv import load_dotenv

    load_dotenv()
    api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        print("Mode offline: GOOGLE_API_KEY belum diisi di .env, "
              "bagian chat mati (tool QR tetap jalan).")
        return None
    try:
        import google.generativeai as genai
    except ImportError:
        print("Mode offline: google-generativeai belum terpasang.")
        return None
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(
        MODEL_ID,
        system_instruction=(
            "Kamu agen QR buat proyek qr-photo-consistency. "
            "Jawab dengan bahasa Indonesia yang santai dan jelas. "
            "Kalau menjelaskan hasil verifikasi foto, selalu sebut "
            "dua sumbu: integritas (REAL/FAKE/UNCERTAIN) dan asal "
            "(REAL PHOTO/AI-GENERATED/UNCERTAIN). Jangan pernah bilang "
            "sebuah foto 'asli' hanya dari integritas REAL saja."
        ),
    )
    prompt = pertanyaan
    if konteks:
        prompt = f"Konteks hasil verifikasi:\n{konteks}\n\nPertanyaan: {pertanyaan}"
    try:
        response = model.generate_content(prompt)
        print(f"Agent: {response.text}")
        return response.text
    except Exception as exc:  # noqa: BLE001 - error API dilaporkan, bukan crash
        print(f"Waduh Error: {exc}")
        return None


def demo() -> None:
    """Alur demo: sign + cek foto contoh. Jalan tanpa key Gemini."""
    print("--- QR Agent Demo ---")
    fixtures = QR_PROJECT_DIR / "test_fixtures"
    jalan = fixtures / "jalan-bogor-narzo-real.jpg"
    cafe = fixtures / "cafe-outfit-man-ai.jpg"
    cafe_qr = fixtures / "cafe-outfit-man-ai.qr.txt"

    print("\n[1] Tandatangani foto asli (jalan Bogor, narzo 50 5G)")
    hasil_sign = sign_foto(str(jalan)) if jalan.exists() else None
    if hasil_sign is None:
        print("Demo berhenti: fixture jalan tidak ketemu.")
        return

    print("\n[2] Cek foto AI (cafe-man) pakai QR yang sudah ada")
    if cafe.exists() and cafe_qr.exists():
        cek_foto(str(cafe), str(cafe_qr))
    else:
        print("Fixture cafe-man tidak ketemu, lewati.")

    print("\n[3] Cek foto yang diedit (jalan di-crop 70%) pakai QR aslinya")
    from PIL import Image

    crop_path = Path("/tmp/qr-agent-demo-crop.jpg")
    with Image.open(jalan) as img:
        w, h = img.size
        img.crop((int(w * 0.15), int(h * 0.15),
                  int(w * 0.85), int(h * 0.85))).save(crop_path)
    checked_crop = cek_foto(str(crop_path), hasil_sign["qr_text"])
    crop_path.unlink(missing_ok=True)

    print("\n[4] Minta Gemini menjelaskan hasil pertama")
    konteks = jelaskan_verdict(hasil_sign["checked"])
    tanya_agent(
        "Jelaskan hasil verifikasi ini dengan singkat ke orang awam.",
        konteks=konteks,
    )
    print("\nDemo selesai.")


def _penggunaan() -> None:
    print(__doc__.strip().split("Perintah:")[1].strip())
    print("\nContoh:")
    print("  python agent.py tanya \"Halo bre! Coba jelasin singkat "
          "apa itu airdrop crypto ke orang awam.\"")


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        demo()
        return
    perintah = args[0].lower()
    if perintah == "sign" and len(args) == 2:
        sign_foto(args[1])
    elif perintah == "cek" and len(args) == 3:
        cek_foto(args[1], args[2])
    elif perintah == "tanya" and len(args) == 2:
        tanya_agent(args[1])
    elif perintah in ("-h", "--help", "help"):
        _penggunaan()
    else:
        print(f"Perintah tidak dikenal: {' '.join(args)}")
        _penggunaan()


if __name__ == "__main__":
    main()
