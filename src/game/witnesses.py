"""
Witness narrative and character configuration module for CyberQuest AI.

Provides centralized, maintainable metadata, avatar representations,
dialogue prompts, and investigative questions/replies for all 11 cases (Q01-Q11).
Prevents narrative degeneration and maintains consistent character identities.
"""

from typing import Dict, List, Optional, Any

# Canonical witness identities and dialogue configuration per case ID
WITNESS_REGISTRY: Dict[str, Dict[str, Any]] = {
    "Q01": {
        "case_id": "Q01",
        "name": "Andi",
        "role": "Siswa Kelas X",
        "avatar_type": "image",
        "avatar_asset": "images/student_andi.png",
        "avatar_placeholder": "👨‍🎓",
        "emotion_initial": {"icon": "😰", "label": "Gelisah"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk menggali keterangan lebih mendalam dari Andi.",
        "questions": [
            {
                "id": "q01_waktu",
                "icon": "⏱️",
                "prompt": "Kapan pesan masuk?",
                "reply": "Andi: \"Pesan itu baru masuk 15 menit lalu pas jam istirahat, Kak! Katanya kalau dalam 30 menit nggak masukin kata sandi, akun LMS dan nilai tugasku langsung dikunci sistem!\"",
                "emotion": {"icon": "⏱️", "label": "Panik Waktu"}
            },
            {
                "id": "q01_langkah",
                "icon": "🛡️",
                "prompt": "Sudah klik tautannya?",
                "reply": "Andi: \"Untung aku belum isi apa-apa di web itu, Kak! Cuma buka sebentar karena takut nilai tugasku hilang. Tapi domain webnya bukan pahoa.sch.id, makanya aku langsung lari cari tim keamanan siber!\"",
                "emotion": {"icon": "💡", "label": "Waspada"}
            }
        ]
    },
    "Q02": {
        "case_id": "Q02",
        "name": "Raka",
        "role": "Teknisi Lab Komputer",
        "avatar_type": "css_class",
        "avatar_class": "q02-avatar-technician",
        "avatar_placeholder": "👨‍💻",
        "emotion_initial": {"icon": "😰", "label": "Panik Lab"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk menggali keterangan teknis dari Raka.",
        "questions": [
            {
                "id": "q02_komputer",
                "icon": "🖥️",
                "prompt": "Komputer mana saja terdampak?",
                "reply": "Raka: \"Ada lima workstation di baris A yang tiba-tiba layarnya berubah merah dan terkunci. File modul praktikum tidak bisa dibuka, lalu muncul instruksi pembayaran tebusan!\"",
                "emotion": {"icon": "🖥️", "label": "5 Komputer Terkunci"}
            },
            {
                "id": "q02_file",
                "icon": "📦",
                "prompt": "File apa yang dijalankan?",
                "reply": "Raka: \"Siswa tadi mengira email itu pembaruan resmi aplikasi ujian. Begitu file unlock.exe dijalankan, ransomware langsung mengenkripsi direktori lokal dan menyebar lewat jaringan lab!\"",
                "emotion": {"icon": "☣️", "label": "Eksekusi Malware"}
            }
        ]
    },
    "Q03": {
        "case_id": "Q03",
        "name": "Nadia",
        "role": "Asisten Praktikum IPA (Kelas XI)",
        "avatar_type": "css_class",
        "avatar_class": "q03-avatar-researcher",
        "avatar_placeholder": "👩‍🔬",
        "emotion_initial": {"icon": "😰", "label": "Cemas Berkas"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk menelusuri kronologi pembagian berkas dari Nadia.",
        "questions": [
            {
                "id": "q03_izin",
                "icon": "🔗",
                "prompt": "Bagaimana izin folder bisa berubah?",
                "reply": "Nadia: \"Awalnya saya cuma membagikan tautan berkas ke guru pembimbing jam 08.12. Tapi jam 08.19 ada riwayat perubahan izin menjadi 'Anyone with link can view'. Saya tidak pernah merasa mengubah izin itu menjadi publik!\"",
                "emotion": {"icon": "🔓", "label": "Izin Berubah Publik"}
            },
            {
                "id": "q03_unduh",
                "icon": "📥",
                "prompt": "Siapa yang mengunduh berkas?",
                "reply": "Nadia: \"Empat menit setelah izinnya publik (jam 08.23), ada log unduhan dari perangkat asing yang tidak terdaftar di inventaris lab IPA! Hasil penelitian kelompok kami bisa bocor atau dimanipulasi orang luar!\"",
                "emotion": {"icon": "📥", "label": "Unduhan Asing"}
            }
        ]
    },
    "Q04": {
        "case_id": "Q04",
        "name": "Pak Budi",
        "role": "Pustakawan",
        "avatar_type": "css_class",
        "avatar_class": "q04-avatar-librarian",
        "avatar_placeholder": "📚",
        "emotion_initial": {"icon": "😰", "label": "Waspada Akun"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk memverifikasi keabsahan email dari Pak Budi.",
        "questions": [
            {
                "id": "q04_kanal",
                "icon": "🏢",
                "prompt": "Kapan dan bagaimana email ini diterima?",
                "reply": "Pak Budi: \"Email masuk pagi ini ke akun admin perpustakaan. Saya belum mengisi formulirnya. Setahu saya, permintaan sinkronisasi biasanya diumumkan lewat kanal internal, bukan melalui email mendadak.\"",
                "emotion": {"icon": "📧", "label": "Domain Palsu"}
            },
            {
                "id": "q04_sandi",
                "icon": "🔑",
                "prompt": "Apa yang biasanya dilakukan untuk memverifikasi permintaan seperti ini?",
                "reply": "Pak Budi: \"Koordinator IT tidak pernah meminta kata sandi admin melalui formulir eksternal. Saya juga belum melihat laporan serupa dari staf lain dan belum memeriksa log akun, jadi itu perlu dikonfirmasi lewat kanal IT yang sudah dikenal.\"",
                "emotion": {"icon": "🛑", "label": "Waspada Phishing"}
            }
        ]
    },
    "Q05": {
        "case_id": "Q05",
        "name": "Pak Danu",
        "role": "Staf Administrasi",
        "avatar_type": "css_class",
        "avatar_class": "q05-avatar-admin",
        "avatar_placeholder": "🏛️",
        "emotion_initial": {"icon": "😰", "label": "Curiga Beasiswa"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk memeriksa legalitas pengumuman dari Pak Danu.",
        "questions": [
            {
                "id": "q05_dana",
                "icon": "💰",
                "prompt": "Dari mana asal program beasiswa ini?",
                "reply": "Pak Danu: \"Pengirim mengaku dari 'Panitia Beasiswa' dengan domain beasiswa-sekolah.org. Padahal semua program beasiswa siswa resmi dari yayasan atau dinas selalu melalui kanal portal sekolah pahoa.sch.id!\"",
                "emotion": {"icon": "📧", "label": "Domain Bukan Resmi"}
            },
            {
                "id": "q05_urgensi",
                "icon": "⏳",
                "prompt": "Mengapa batas waktunya cuma 2 jam?",
                "reply": "Pak Danu: \"Mereka mengklaim kita cuma punya waktu 2 jam untuk mengisi password akun sekolah di freehost.com agar beasiswa Rp5 juta tidak hangus. Ini pola ancaman psikologis tipikal penipuan siber!\"",
                "emotion": {"icon": "⏳", "label": "Tekanan 2 Jam"}
            }
        ]
    },
    "Q06": {
        "case_id": "Q06",
        "name": "Ibu Siti",
        "role": "Guru Bimbingan Konseling (BK)",
        "avatar_type": "css_class",
        "avatar_class": "q06-avatar-counselor",
        "avatar_placeholder": "👩‍💼",
        "emotion_initial": {"icon": "😰", "label": "Cemas Privasi"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk menggali keterangan dari Ibu Siti mengenai berkas konseling siswa.",
        "questions": [
            {
                "id": "q06_dokumen",
                "icon": "📑",
                "prompt": "Dokumen apa yang dilaporkan bocor?",
                "reply": "Ibu Siti: \"Catatan konseling pribadi beberapa siswa dilaporkan bisa diakses tanpa login. Saya menerima email yang meminta saya login ulang ke tautan eksternal untuk 'memverifikasi keamanan berkas', padahal formulir itu bukan di portal sekolah!\"",
                "emotion": {"icon": "🔒", "label": "Privasi Terancam"}
            },
            {
                "id": "q06_tautan",
                "icon": "🔗",
                "prompt": "Apakah Ibu sempat membuka tautan tersebut?",
                "reply": "Ibu Siti: \"Saya hampir membukanya karena ada logo dinas di header email. Tapi begitu saya periksa alamat pengirimnya, domainnya bimbingan-konseling.invalid dan bukan domain resmi sekolah. Segera saya hubungi tim detektif!\"",
                "emotion": {"icon": "🛑", "label": "Waspada Phishing"}
            }
        ]
    },
    "Q07": {
        "case_id": "Q07",
        "name": "Ibu Mira",
        "role": "Petugas UKS",
        "avatar_type": "css_class",
        "avatar_class": "q07-avatar-nurse",
        "avatar_placeholder": "🩺",
        "emotion_initial": {"icon": "😰", "label": "Anomali Rekam Medis"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk memeriksa kronologi anomali data kesehatan bersama Ibu Mira.",
        "questions": [
            {
                "id": "q07_rekammedis",
                "icon": "📋",
                "prompt": "Perubahan apa yang terdeteksi pada data UKS?",
                "reply": "Ibu Mira: \"Riwayat alergi dan golongan darah beberapa siswa diubah secara mendadak. Ada pesan yang mendesak saya mengirimkan kata sandi akun bersama UKS ke situs health-record-fix.invalid agar sistem tidak error.\"",
                "emotion": {"icon": "⚠️", "label": "Data Berubah"}
            },
            {
                "id": "q07_akunbersama",
                "icon": "👥",
                "prompt": "Siapa saja yang memegang akses akun UKS?",
                "reply": "Ibu Mira: \"Selama ini akun UKS dipakai bergantian oleh staf piket tanpa kata sandi unik per orang. Kami menduga ada pihak luar yang memanfaatkan kelengahan akun bersama dan mengirim email manipulatif ini!\"",
                "emotion": {"icon": "🔑", "label": "Akun Bersama Rentan"}
            }
        ]
    },
    "Q08": {
        "case_id": "Q08",
        "name": "Pak Joko",
        "role": "Petugas Keamanan & Parkir",
        "avatar_type": "css_class",
        "avatar_class": "q08-avatar-security",
        "avatar_placeholder": "👮",
        "emotion_initial": {"icon": "😰", "label": "Palang Macet"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk menanyakan kendala gerbang otomatis kepada Pak Joko.",
        "questions": [
            {
                "id": "q08_palang",
                "icon": "🚧",
                "prompt": "Bagaimana gerbang parkir bisa terganggu?",
                "reply": "Pak Joko: \"Tadi pagi palang otomatis menolak kartu akses guru dan siswa, tapi beberapa kendaraan asing justru tercatat bebas masuk. Layar kontroler menampilkan pesan bahwa kami harus login ke web remote asing!\"",
                "emotion": {"icon": "🛑", "label": "Gerbang Diretas"}
            },
            {
                "id": "q08_kredensial",
                "icon": "📲",
                "prompt": "Apakah ada instruksi mencurigakan yang diterima?",
                "reply": "Pak Joko: \"Ada pesan SMS dan email ke tablet pos satpam mengaku dari teknisi vendor IoT parkir, meminta kata sandi admin gerbang di situs campus-gate-cloud.invalid. Jelas ini upaya pengambilalihan sistem!\"",
                "emotion": {"icon": "🔍", "label": "Manipulasi IoT"}
            }
        ]
    },
    "Q09": {
        "case_id": "Q09",
        "name": "Ustadz Mansur",
        "role": "Pengurus Masjid Sekolah",
        "avatar_type": "css_class",
        "avatar_class": "q09-avatar-mosque",
        "avatar_placeholder": "🕌",
        "emotion_initial": {"icon": "😰", "label": "QR Terganti"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk menelusuri stiker kode QR bersama Ustadz Mansur.",
        "questions": [
            {
                "id": "q09_qrcodesticker",
                "icon": "📷",
                "prompt": "Bagaimana pemalsuan QR donasi diketahui?",
                "reply": "Ustadz Mansur: \"Salah satu jamaah guru melapor bahwa saat memindai QR donasi di kotak infak, nama rekening tujuan yang muncul bukan rekening masjid sekolah, melainkan rekening pribadi orang lain!\"",
                "emotion": {"icon": "🔍", "label": "Nama Tidak Cocok"}
            },
            {
                "id": "q09_tempelan",
                "icon": "🏷️",
                "prompt": "Apakah fisik stiker QR sudah diperiksa?",
                "reply": "Ustadz Mansur: \"Benar! Ada stiker QR palsu tipis yang ditempelkan menutupi kode QR resmi masjid. Ditambah lagi, ada email tiruan yang meminta pengurus memverifikasi PIN melalui tautan donasi-masjid.invalid!\"",
                "emotion": {"icon": "⚠️", "label": "Stiker Tiruan"}
            }
        ]
    },
    "Q10": {
        "case_id": "Q10",
        "name": "Ibu Dewi",
        "role": "Kasir Kantin Utama",
        "avatar_type": "css_class",
        "avatar_class": "q10-avatar-cashier",
        "avatar_placeholder": "🍱",
        "emotion_initial": {"icon": "😰", "label": "Transaksi Melenceng"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk menggali kronologi transaksi pembayaran dari Ibu Dewi.",
        "questions": [
            {
                "id": "q10_transaksi",
                "icon": "💳",
                "prompt": "Apa kejanggalan pada transaksi pembayaran siswa?",
                "reply": "Ibu Dewi: \"Beberapa siswa sudah scan QRIS dan saldonya terpotong, tapi tidak masuk ke dashboard kasir kami. Nama gerai di struk digital siswa ternyata berbeda satu huruf dari nama kantin resmi!\"",
                "emotion": {"icon": "⚠️", "label": "Merchant Palsu"}
            },
            {
                "id": "q10_refundlink",
                "icon": "🔗",
                "prompt": "Apakah kasir menerima pesan bantuan pemulihan?",
                "reply": "Ibu Dewi: \"Iya, ada pesan WhatsApp mengaku dari layanan merchant qris-merchant-check.invalid yang menyuruh saya memasukkan PIN transaksi agar uang siswa bisa di-refund. Saya curiga ini phising kredensial!\"",
                "emotion": {"icon": "🛑", "label": "Pancingan PIN"}
            }
        ]
    },
    "Q11": {
        "case_id": "Q11",
        "name": "Fajar",
        "role": "Panitia Acara (Ruang Serbaguna)",
        "avatar_type": "css_class",
        "avatar_class": "q11-avatar-committee",
        "avatar_placeholder": "🎪",
        "emotion_initial": {"icon": "😰", "label": "Wi-Fi Palsu"},
        "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk memeriksa anomali jaringan bersama Fajar.",
        "questions": [
            {
                "id": "q11_ssid",
                "icon": "📶",
                "prompt": "Bagaimana Wi-Fi acara tiruan ini beroperasi?",
                "reply": "Fajar: \"Di ruang serbaguna muncul SSID tanpa sandi bernama 'EVENT-STAFF-FREE'. Peserta yang tersambung langsung diarahkan ke portal login palsu yang meniru halaman sekolah pahoa!\"",
                "emotion": {"icon": "📡", "label": "Evil Twin Wi-Fi"}
            },
            {
                "id": "q11_portal",
                "icon": "🌐",
                "prompt": "Data apa yang berusaha dicuri portal tersebut?",
                "reply": "Fajar: \"Halaman login meminta nomor induk dan kata sandi akun sekolah peserta dengan alasan 'verifikasi kehadiran seminar'. Padahal panitia resmi tidak pernah membuat jaringan Wi-Fi terpisah!\"",
                "emotion": {"icon": "🔑", "label": "Pencurian Akun"}
            }
        ]
    }
}

# Explicit safe fallback when a case ID has no registered witness
SAFE_DEFAULT_WITNESS: Dict[str, Any] = {
    "case_id": "UNKNOWN",
    "name": "Saksi Insiden",
    "role": "Pelapor Kasus",
    "avatar_type": "placeholder",
    "avatar_placeholder": "👤",
    "emotion_initial": {"icon": "❓", "label": "Menunggu Keterangan"},
    "initial_dialogue": "Pilih opsi pertanyaan investigatif di bawah untuk meminta informasi dari pelapor insiden.",
    "questions": [
        {
            "id": "gen_kronologi",
            "icon": "⏱️",
            "prompt": "Bagaimana kronologi awal kejadian?",
            "reply": "Saksi Insiden: \"Kejadian ini terjadi secara tiba-tiba dan menimbulkan kejanggalan pada sistem. Harap periksa bukti artefak dan analisis keamanan sebelum mengambil tindakan.\"",
            "emotion": {"icon": "🔍", "label": "Memeriksa Bukti"}
        },
        {
            "id": "gen_verifikasi",
            "icon": "🛡️",
            "prompt": "Langkah apa yang sudah dicoba?",
            "reply": "Saksi Insiden: \"Saya belum mengambil tindakan berisiko dan langsung mengisolasi sistem untuk dilaporkan ke tim investigasi siber sekolah.\"",
            "emotion": {"icon": "💡", "label": "Waspada"}
        }
    ]
}


def get_witness_config(case_id: str) -> Dict[str, Any]:
    """
    Retrieve witness configuration for a given case_id.
    
    Guarantees a safe, dedicated witness identity without silently
    defaulting to another case's persona.
    """
    if not case_id:
        return SAFE_DEFAULT_WITNESS.copy()
    cid = str(case_id).strip().upper()
    return WITNESS_REGISTRY.get(cid, SAFE_DEFAULT_WITNESS.copy())


def get_all_witness_configs() -> Dict[str, Dict[str, Any]]:
    """Return dictionary of all registered witness configs."""
    return WITNESS_REGISTRY

