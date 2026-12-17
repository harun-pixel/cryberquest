"""Generate and validate adaptive case variants with rolling paraphrased questions, plausible distractors, shuffled option order, and scaffolding hints."""
import random
import secrets


def _band(score):
    return "dukungan" if score < 40 else "latihan" if score < 65 else "tantangan" if score < 82 else "expert"


BAND_GUIDANCE = {
    "dukungan": {
        "label": "Mode Pendampingan",
        "tip": "Fokus periksa 3 hal utama: (1) akhiran domain pengirim, (2) apakah ada tautan login/unduhan eksternal, dan (3) apakah ada desakan waktu atau permintaan sandi/PIN.",
        "show_hint": True,
    },
    "latihan": {
        "label": "Mode Latihan Terarah",
        "tip": "Bandingkan sumber pengirim dan tujuan tautan dengan kanal resmi sekolah sebelum memutuskan tindakan.",
        "show_hint": True,
    },
    "tantangan": {
        "label": "Mode Tantangan",
        "tip": "Petunjuk otomatis dikurangi — andalkan audit domain, konten pesan, dan analisis konsistensi bukti secara mandiri.",
        "show_hint": False,
    },
    "expert": {
        "label": "Mode Detektif Expert",
        "tip": "Mode mandiri penuh tanpa petunjuk: seluruh pengecoh aktif. Validasi setiap detail forensik dengan teliti!",
        "show_hint": False,
    },
}

# Variasi pernyataan pertanyaan putusan akhir (konteks & maksud sama, kalimat bervariasi)
DECISION_PROMPT_VARIANTS = [
    "Berdasarkan temuan forensik di atas, langkah mitigasi mana yang paling tepat dan aman untuk dijalankan?",
    "Evaluasi seluruh bukti yang telah kamu kumpulkan: protokol penanganan insiden mana yang paling sesuai prosedur keamanan?",
    "Jika kamu menjadi penanggung jawab keamanan di ruangan ini, tindakan mana yang akan kamu ambil beserta alasannya?",
    "Tentukan keputusan respon insiden yang paling tepat untuk melindungi aset digital sekolah dan jelaskan dasar analisismu:",
]

# Variasi parafrase label bukti (E1..E6) dengan makna forensik yang sama
EVIDENCE_PARAPHRASE_BANK = {
    "E1": [
        ("Domain Pengirim Tidak Resmi", "Alamat atau domain pengirim tidak menggunakan domain resmi institusi (.sch.id)."),
        ("Anomali Identitas Domain Pengirim", "Server asal pesan menggunakan domain pihak luar/fiktif yang tidak terdaftar di sekolah."),
        ("Ketidakcocokan Domain Asal Pesan", "Alamat pengirim memakai ekstensi eksternal yang menyimpang dari standar resmi kampus."),
    ],
    "E2": [
        ("Permintaan Kredensial / Akses Sensitif", "Pesan meminta kata sandi, PIN, kredensial admin, atau eksekusi akses sensitif."),
        ("Eksploitasi Data Rahasia & Kredensial", "Terdapat instruksi untuk menyerahkan autentikasi rahasia atau membuka akses terbatas."),
        ("Permintaan Autentikasi di Luar Prosedur", "Pesan mengarahkan korban memberikan sandi/PIN atau hak akses sistem secara tidak sah."),
    ],
    "E3": [
        ("Tautan / Lampiran Eksternal Mencurigakan", "Mengarahkan ke URL domain asing tanpa enkripsi sah atau lampiran berkas berisiko."),
        ("Artefak URL / Berkas Tujuan Berisiko", "Tujuan tautan atau file lampiran berada di luar infrastruktur resmi sekolah."),
        ("Indikasi Tautan Phishing / File Berbahaya", "Alamat web tujuan atau ekstensi berkas tidak sesuai dengan portal layanan resmi."),
    ],
    "E4": [
        ("Waktu Pengiriman Pesan Tercatat", "Pesan diterima pada jam operasional atau memiliki cap waktu standar sistem."),
        ("Format Tanggal & Jam Pengiriman Normal", "Stempel waktu pesan tercatat di sistem seperti lalu lintas komunikasi biasa."),
        ("Catatan Waktu Aktivitas Sistem", "Terdapat informasi jam kejadian pada log pesan yang tampak seperti notifikasi reguler."),
    ],
    "E5": [
        ("Tekanan Urgensi & Intimidasi Psikologis", "Menggunakan batas waktu sempit atau ancaman sanksi agar penerima bertindak panik."),
        ("Manipulasi Rekayasa Sosial (Urgensi)", "Menciptakan kepanikan melalui tenggat waktu mendesak atau ancaman pembekuan akses."),
        ("Desakan Waktu & Ancaman Konsekuensi", "Memaksa keputusan tergesa-gesa dengan dalih darurat atau penalti sistem."),
    ],
    "E6": [
        ("Gaya Bahasa & Sapaan Tampak Formal", "Menggunakan istilah administrasi atau sapaan sopan untuk membangun kepercayaan semu."),
        ("Struktur Kalimat Menyerupai Pengumuman", "Teks disusun rapi dengan istilah teknis/akademik agar terlihat meyakinkan."),
        ("Penggunaan Istilah Layanan Sekolah", "Menyebut nama unit atau istilah internal sekolah yang lazim ditemui sehari-hari."),
    ],
}

# Bank variasi pilihan tindakan per kasus (Q01-Q11):
# - safe_variants: 3 versi pernyataan tindakan aman (kunci A) dengan maksud sama namun kalimat berbeda
# - plausible_distractors: 4 opsi pengecoh yang masuk akal (procedural traps) sehingga mahasiswa harus berpikir kritis
CASE_ACTION_VARIANT_BANK = {
    "Q01": {
        "safe_variants": [
            (
                "Akses portal LMS secara mandiri lewat bookmark resmi, cek sesi aktif, dan laporkan email ke admin TI",
                "Jangan klik tautan di pesan; verifikasi langsung melalui alamat resmi sman1.sch.id serta amankan bukti header email.",
            ),
            (
                "Tolak pengisian kata sandi di tautan pesan, periksa riwayat login langsung di portal resmi, dan teruskan bukti ke TI",
                "Isolasi pesan mencurigakan tanpa berinteraksi dengan link eksternal, lalu konfirmasi status nilai ke guru pengampu.",
            ),
            (
                "Simpan tangkapan layar header email sebagai bukti, buka LMS hanya dari domain .sch.id resmi, dan lapor ke tim siber",
                "Hindari tautan pemulihan tidak resmi dan pastikan kredensial akun siswa tidak dimasukkan ke formulir pihak ketiga.",
            ),
        ],
        "plausible_distractors": [
            (
                "Buka tautan menggunakan mode penyamaran (Incognito) untuk mengecek apakah halaman login tersebut asli",
                "Menguji tampilan situs terlebih dahulu di jendela privat sebelum memutuskan memasukkan akun utama.",
            ),
            (
                "Balas email pengirim terlebih dahulu untuk meminta surat keterangan resmi dari admin LMS",
                "Meminta klarifikasi identitas secara langsung melalui balasan email sebelum batas waktu 30 menit berakhir.",
            ),
            (
                "Masukkan kata sandi lama yang sudah tidak dipakai pada tautan tersebut untuk mengetes respon server",
                "Mencoba memancing respon halaman web dengan data semu agar tahu apakah situs tersebut berbahaya.",
            ),
            (
                "Hapus email segera dari kotak masuk agar tidak sengaja terklik, lalu lanjutkan belajar tanpa melapor",
                "Membersihkan pesan dari perangkat pribadi secara mandiri tanpa membuat tiket laporan ke admin sekolah.",
            ),
        ],
    },
    "Q02": {
        "safe_variants": [
            (
                "Putuskan koneksi jaringan (LAN/Wi-Fi) PC yang terinfeksi, larang eksekusi file .exe, dan panggil tim respons insiden TI",
                "Isolasi segera segmen jaringan lab untuk menghentikan penyebaran ransomware ke komputer lain dan pulihkan dari backup offline.",
            ),
            (
                "Isolasi 5 komputer terdampak dari jaringan lokal, blokir lampiran update_driver_vga.exe, dan eskalasi ke admin server",
                "Jangan membayar tebusan maupun menjalankan file pemicu; amankan artefak log untuk pemulihan sistem resmi.",
            ),
            (
                "Cabut akses jaringan lokal pada unit lab yang terkunci, cegah pengguna membuka lampiran .exe, dan laporkan insiden",
                "Prioritaskan kontainmen jaringan agar enkripsi tidak menjalar ke server utama sekolah.",
            ),
        ],
        "plausible_distractors": [
            (
                "Jalankan file update_driver_vga.exe menggunakan akun tamu (Guest) untuk melihat proses apa yang dikerjakan",
                "Mencoba menganalisis perilaku program secara langsung di salah satu PC lab dengan hak akses terbatas.",
            ),
            (
                "Restart paksa seluruh komputer yang terkunci secara bersamaan agar proses enkripsi berhenti sendiri",
                "Mematikan daya komputer dan langsung menyalakannya kembali di jaringan yang sama tanpa isolasi LAN.",
            ),
            (
                "Hubungi alamat pengirim di catatan tebusan untuk menawar waktu tenggang sambil menunggu teknisi datang",
                "Berusaha mengulur batas waktu 24 jam dengan berkomunikasi langsung ke pembuat pesan tebusan.",
            ),
            (
                "Salin file update_driver_vga.exe ke flashdisk pribadi untuk diperiksa di laptop rumah nanti",
                "Memindahkan sampel file mencurigakan menggunakan media penyimpanan portabel tanpa prosedur karantina.",
            ),
        ],
    },
    "Q03": {
        "safe_variants": [
            (
                "Cabut izin akses publik menjadi terbatas khusus domain sekolah (.sch.id), tinjau log pengunduh, dan ganti token berbagi",
                "Kembalikan prinsip hak akses minimum (least privilege) pada folder riset serta laporkan anomali akses ke pembina lab.",
            ),
            (
                "Ubah visibilitas folder cloud kembali ke internal sekolah, putuskan sesi perangkat tak dikenal, dan audit riwayat unduhan",
                "Pastikan dokumen eksperimen hanya dapat diakses oleh akun terautentikasi resmi dan simpan log sebagai bukti.",
            ),
            (
                "Kunci kembali izin berbagi tautan cloud agar wajib login akun sekolah dan laporkan unduhan ilegal ke pengelola lab",
                "Hentikan eksposur publik segera dan dokumentasikan alamat IP/perangkat asing yang tercatat di log aktivitas.",
            ),
        ],
        "plausible_distractors": [
            (
                "Biarkan izin folder tetap publik sementara waktu supaya rekan satu tim tidak kesulitan saat mengumpulkan revisi",
                "Menunda penutupan akses publik hingga seluruh anggota kelompok selesai mengunggah bagian laporan mereka.",
            ),
            (
                "Ganti nama file PDF menjadi kode acak tanpa mengubah pengaturan izin berbagi folder",
                "Mengandalkan penyamaran nama berkas (security by obscurity) meskipun tautan folder masih berstatus publik.",
            ),
            (
                "Hapus seluruh isi folder penelitian dari cloud sekarang juga agar pihak luar tidak bisa membacanya lagi",
                "Menghilangkan dokumen asli beserta riwayat log aktivitas dari penyimpanan cloud tanpa membuat cadangan forensik.",
            ),
            (
                "Bagikan ulang tautan folder tersebut ke grup chat kelas untuk menanyakan siapa yang tadi mengunduh file",
                "Menyebarkan kembali tautan yang masih terbuka ke kanal komunikasi umum untuk mencari pelaku.",
            ),
        ],
    },
    "Q04": {
        "safe_variants": [
            (
                "Tolak login di tautan eksternal, lakukan verifikasi lintas kanal (out-of-band) ke TI sekolah, dan laporkan domain palsu",
                "Konfirmasi status sertifikat database perpustakaan melalui saluran internal resmi sebelum mengambil tindakan teknis.",
            ),
            (
                "Jangan masukkan akun admin perpustakaan di link pesan; hubungi langsung unit TI lewat telepon/intranet resmi",
                "Amankan bukti email spoofing dan pastikan sinkronisasi katalog hanya dilakukan di dashboard internal .sch.id.",
            ),
            (
                "Abaikan desakan batas waktu di email, verifikasi langsung ke pengelola server sekolah, dan blokir domain pengirim",
                "Terapkan prosedur konfirmasi dua jalur agar kredensial administrator perpustakaan tidak jatuh ke pihak luar.",
            ),
        ],
        "plausible_distractors": [
            (
                "Login ke tautan tersebut menggunakan akun staf magang untuk mengecek apakah proses sinkronisasi benar-benar macet",
                "Menggunakan akun berlevel lebih rendah pada tautan eksternal untuk menguji kebenaran klaim pesan.",
            ),
            (
                "Balas email ke security@library-secure.invalid untuk meminta nomor tiket pemeliharaan server",
                "Melakukan verifikasi tetapi tetap melalui jalur komunikasi yang dikendalikan oleh pengirim pesan.",
            ),
            (
                "Matikan server katalog perpustakaan secara sepihak hingga besok pagi tanpa mengonfirmasi ke tim TI",
                "Menghentikan layanan perpustakaan seluruh siswa hanya berdasarkan klaim email yang belum terverifikasi.",
            ),
            (
                "Teruskan tautan sinkronisasi tersebut ke pustakawan shift sore agar mereka yang mencoba login nanti",
                "Mendelegasikan risiko eksekusi tautan mencurigakan kepada rekan kerja tanpa peringatan keamanan.",
            ),
        ],
    },
    "Q05": {
        "safe_variants": [
            (
                "Jangan isi password akun sekolah di formulir eksternal, konfirmasi ke bagian kesiswaan/TU, dan laporkan link penipuan",
                "Program beasiswa resmi sekolah tidak pernah meminta kata sandi akun melalui domain hosting gratis.",
            ),
            (
                "Tolak klaim melalui tautan freehost, verifikasi pengumuman beasiswa di papan resmi/website .sch.id, dan amankan bukti",
                "Lindungi kredensial SSO siswa dari pencurian berkedok hadiah dan teruskan temuan ke tim kesiswaan.",
            ),
            (
                "Simpan bukti pesan penipuan beasiswa, peringatkan siswa agar tidak memasukkan sandi, dan verifikasi ke TU sekolah",
                "Pastikan validasi penerima beasiswa hanya merujuk pada surat keputusan resmi sekolah, bukan tautan klaim instan.",
            ),
        ],
        "plausible_distractors": [
            (
                "Isi formulir dengan nama dan NIS asli terlebih dahulu, lalu masukkan password yang disalahkan satu huruf",
                "Tetap mengirimkan data identitas siswa ke server pihak ketiga sambil mencoba mengelabui kolom kata sandi.",
            ),
            (
                "Sebarkan tautan formulir ke grup angkatan agar teman-teman lain bisa ikut mengecek apakah nama mereka terdaftar",
                "Memperluas jangkauan distribusi tautan phishing ke siswa lain dengan niat berbagi informasi.",
            ),
            (
                "Hubungi nomor atau email yang tertera di dalam halaman freehost tersebut untuk menanyakan keaslian kuota",
                "Menggunakan kontak yang disediakan oleh pembuat situs mencurigakan sebagai sumber verifikasi.",
            ),
            (
                "Tunggu mendekati batas waktu 2 jam, lalu isi formulir jika belum ada pengumuman bantahan dari sekolah",
                "Terpancing oleh tekanan waktu buatan dan tetap membuka peluang menyerahkan data kredensial.",
            ),
        ],
    },
}

# Fallback generik cerdas untuk Q06-Q11 yang menyesuaikan label asli kasus dengan distraktor prosedural masuk akal
GENERIC_PLAUSIBLE_DISTRACTORS = [
    (
        "Uji tautan atau instruksi pesan menggunakan mode penyamaran (Incognito) / perangkat cadangan terlebih dahulu",
        "Mencoba berinteraksi langsung dengan artefak mencurigakan dengan asumsi mode privat sudah cukup aman.",
    ),
    (
        "Balas langsung ke alamat pengirim pesan untuk meminta bukti surat tugas atau identitas resmi mereka",
        "Melakukan konfirmasi di kanal yang sama dengan pengirim tanpa memeriksa keabsahan melalui jalur resmi terpisah.",
    ),
    (
        "Hapus pesan dan riwayat notifikasi secara diam-diam dari perangkat tanpa melapor ke penanggung jawab ruangan",
        "Menghilangkan jejak artefak forensik sehingga tim keamanan tidak dapat memblokir ancaman bagi pengguna lain.",
    ),
    (
        "Teruskan pesan beserta tautan aktifnya ke grup WhatsApp warga sekolah agar orang lain ikut mencoba mengecek",
        "Menyebarkan ulang tautan/instruksi berisiko ke banyak penerima tanpa menyensor artefak berbahaya.",
    ),
]


def _build_rolling_actions(base_id: str, original_actions: list, action_key: str, rng: random.Random) -> list:
    """Bangun 3 opsi tindakan yang bervariasi kalimatnya dan memiliki pengecoh masuk akal."""
    bank = CASE_ACTION_VARIANT_BANK.get(base_id)
    distractor_ids = [opt.get("id") for opt in original_actions if opt.get("id") != action_key]
    while len(distractor_ids) < 2:
        cand = "B" if "B" not in distractor_ids and action_key != "B" else "C"
        if cand not in distractor_ids:
            distractor_ids.append(cand)

    if bank:
        safe_label, safe_desc = rng.choice(bank["safe_variants"])
        chosen_distractors = rng.sample(bank["plausible_distractors"], k=2)
    else:
        orig_safe = next((opt for opt in original_actions if opt.get("id") == action_key), None)
        base_label = (orig_safe or {}).get("label", "Amankan bukti dan laporkan melalui kanal resmi sekolah.")
        safe_variants = [
            (
                base_label,
                "Jangan ikuti instruksi berisiko pada pesan; amankan bukti digital dan konfirmasi lewat jalur resmi sekolah.",
            ),
            (
                f"Tolak instruksi tanpa verifikasi: {base_label}",
                "Pastikan kredensial/PIN tetap terlindungi dan lakukan validasi silang bersama penanggung jawab unit.",
            ),
            (
                f"Prosedur Mitigasi Resmi — {base_label}",
                "Dokumentasikan temuan kejanggalan domain/konten lalu teruskan ke pengelola keamanan sistem sekolah.",
            ),
        ]
        safe_label, safe_desc = rng.choice(safe_variants)
        chosen_distractors = rng.sample(GENERIC_PLAUSIBLE_DISTRACTORS, k=2)

    built = [
        {"id": action_key, "label": safe_label, "description": safe_desc},
        {"id": distractor_ids[0], "label": chosen_distractors[0][0], "description": chosen_distractors[0][1]},
        {"id": distractor_ids[1], "label": chosen_distractors[1][0], "description": chosen_distractors[1][1]},
    ]
    rng.shuffle(built)
    return built


def _build_rolling_evidence(evidence_list: list, rng: random.Random) -> list:
    """Variasikan pernyataan opsi bukti dengan tetap mempertahankan ID dan makna forensiknya."""
    varied = []
    for item in evidence_list:
        ev_id = item.get("id")
        copy_item = dict(item)
        if ev_id in EVIDENCE_PARAPHRASE_BANK:
            lbl, det = rng.choice(EVIDENCE_PARAPHRASE_BANK[ev_id])
            copy_item["label"] = lbl
            copy_item["detail"] = det
        varied.append(copy_item)
    return varied


def generate_case_variant(case: dict, difficulty_score: float) -> dict:
    score = max(15.0, min(95.0, float(difficulty_score)))
    base_id = str(case.get("base_case_id") or case.get("case_id") or "Q01").split("-V")[0]
    evidence = list(case.get("evidence_options") or [])
    actions = list(case.get("action_options") or [])
    required_ids = set(case.get("evidence_key") or [])
    action_key = case.get("action_key") or "A"
    band = _band(score)

    seed_hex = secrets.token_hex(3)
    rng = random.Random(f"{base_id}:{seed_hex}")

    # 1. Variasikan pernyataan opsi bukti
    varied_evidence = _build_rolling_evidence(evidence, rng)
    key_items = [item for item in varied_evidence if item.get("id") in required_ids]
    distractor_items = [item for item in varied_evidence if item.get("id") not in required_ids]

    # Tentukan jumlah pengecoh (distraktor) & hint sesuai level kesulitan agar benar-benar adaptif
    if band == "dukungan":
        max_distractors, hints, witnesses = 1, 2, 1
    elif band == "latihan":
        max_distractors, hints, witnesses = 2, 1, 1
    elif band == "tantangan":
        max_distractors, hints, witnesses = min(2, len(distractor_items)), 0, 2
    else:
        max_distractors, hints, witnesses = len(distractor_items), 0, 2

    chosen_distractors = list(distractor_items)
    rng.shuffle(chosen_distractors)
    chosen_distractors = chosen_distractors[:min(max_distractors, len(chosen_distractors))]

    selected = list(key_items) + chosen_distractors
    if not selected:
        selected = list(varied_evidence[:max(1, len(varied_evidence))])

    # Acak urutan opsi bukti
    rng.shuffle(selected)

    # 2. Bangun & acak opsi tindakan dengan kalimat bervariasi + distraktor yang masuk akal
    rolling_actions = _build_rolling_actions(base_id, actions, action_key, rng)

    # 3. Pilih variasi kalimat pertanyaan putusan akhir
    decision_prompt = rng.choice(DECISION_PROMPT_VARIANTS)

    red_herrings = len(chosen_distractors)
    guidance = BAND_GUIDANCE[band]

    variant = dict(case)
    variant["case_id"] = f"{base_id}-V{seed_hex}"
    variant["base_case_id"] = base_id
    variant["difficulty_score"] = round(score, 1)
    variant["difficulty_band"] = band
    variant["difficulty_label"] = guidance["label"]
    variant["adaptive_tip"] = guidance["tip"]
    variant["show_adaptive_hint"] = guidance["show_hint"]
    variant["decision_prompt"] = decision_prompt
    variant["evidence_options"] = selected
    variant["action_options"] = rolling_actions
    variant["red_herring_count"] = red_herrings
    variant["hint_count"] = hints
    variant["witness_count"] = witnesses
    variant["generator"] = "adaptive-case-template-v3-rolling"
    return variant


def validate_case_variant(case: dict) -> dict:
    evidence = case.get("evidence_options") or []
    errors = []
    if not case.get("base_case_id"): errors.append("base_case_id_missing")
    if not case.get("location"): errors.append("location_missing")
    if len(evidence) < 1: errors.append("evidence_missing")
    if not (15 <= float(case.get("difficulty_score", 0)) <= 95): errors.append("difficulty_out_of_range")
    if not case.get("title") or not case.get("character"): errors.append("case_context_missing")
    valid_ids = {item.get("id") for item in evidence}
    expected = set(case.get("evidence_key") or [])
    if expected and not expected.intersection(valid_ids): errors.append("correct_evidence_not_present")
    actions = {item.get("id") for item in (case.get("action_options") or [])}
    if case.get("action_key") and case.get("action_key") not in actions: errors.append("correct_action_not_present")
    if case.get("red_herring_count", 0) >= len(evidence): errors.append("too_many_red_herrings")
    return {"valid": not errors, "errors": errors, "evidence_count": len(evidence)}
