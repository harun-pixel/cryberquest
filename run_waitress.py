"""
Runner script for CyberQuest AI production / LAN pilot using Waitress WSGI server.

Windows LAN Deployment:
Usage:
    python run_waitress.py

Environment Variables:
    FLASK_HOST (default: 0.0.0.0)
    FLASK_PORT (default: 5000)
    WAITRESS_THREADS (default: 8)
    FLASK_SECRET_KEY (required in production)
    FACILITATOR_PASSKEY (required in production)
"""

import os
import sys
from waitress import serve
from app import app


def main():
    host = os.environ.get("FLASK_HOST", "0.0.0.0")
    port = int(os.environ.get("FLASK_PORT", 5000))
    threads = int(os.environ.get("WAITRESS_THREADS", 8))

    print("=" * 65)
    print("  CYBERQUEST AI — WAITRESS PRODUCTION WSGI SERVER")
    print("=" * 65)
    print(f"  [+] Host Binding   : {host}")
    print(f"  [+] Port           : {port}")
    print(f"  [+] Worker Threads : {threads} concurrent threads")
    print(f"  [+] Environment    : {os.environ.get('CYBERQUEST_ENV', 'development')}")
    print(f"  [+] Status         : Serving HTTP requests for LAN pilot...")
    print("=" * 65)

    try:
        serve(app, host=host, port=port, threads=threads)
    except KeyboardInterrupt:
        print("\n[!] Server dihentikan oleh pengguna.")
        sys.exit(0)


if __name__ == "__main__":
    main()

