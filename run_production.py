"""
Runner Server Produksi CyberQuest AI (Multi-threaded Waitress WSGI).
Mendukung 50-200 concurrent user tanpa lag untuk turnamen atau ujian online.
"""
import os
import socket
from waitress import serve
from app import app


def get_local_ip():
    """Mendapatkan alamat IP lokal perangkat dalam jaringan Wi-Fi/LAN."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    threads = int(os.environ.get("SERVER_THREADS", 16))
    local_ip = get_local_ip()

    print("=" * 60)
    print("🚀 CYBERQUEST AI - SERVER PRODUKSI MULTIPLAYER AKTIF")
    print("=" * 60)
    print(f"📡 Port     : {port}")
    print(f"⚡ Threads  : {threads} worker threads (Concurrent Safe)")
    print(f"💻 Browser Laptop Ini : http://localhost:{port}")
    print(f"📱 HP/Laptop Siswa (Wi-Fi Sekolah) : http://{local_ip}:{port}")
    print("=" * 60)
    print("Menjalankan server...")

    serve(app, host="0.0.0.0", port=port, threads=threads)

