"""Indonesian message text. Data only, no logic."""

DECIMAL = ","
THOUSANDS = "."
EVENT_TZ = "Asia/Jakarta"
EVENT_TZ_LABEL = "WIB"

VERSION_LABELS = {
    "H1": "H1",
    "M30": "M30",
    "M15": "M15",
    "M30-AI": "M30-AI",
    "M15-AI": "M15-AI",
    "M15-AI + Berita": "M15-AI + Berita",
    "M15-AI + News": "M15-AI + Berita",
    "Lawan Paus (H1)": "Lawan Paus (H1)",
    "Whale Fade (H1)": "Lawan Paus (H1)",
}

CATEGORY_LABELS = {
    "stop_out": "saldo habis sebelum stop loss (ukuran posisi)",
    "false_stop": "kena stop loss dulu, target tercapai sesudahnya",
    "near_tp_reversal": "hampir sampai target lalu berbalik",
    "gave_back": "sempat untung lalu berbalik",
    "wrong_direction_against_day":
        "arah salah, melawan gerakan hari itu",
    "wrong_direction": "arah salah sejak awal",
    "no_follow_through": "tidak sampai target sampai market close",
    "news_exit": "ditutup sebelum pengumuman besar",
    "reversal": "harga berbalik sesudah entry",
}

DAY_NAMES = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu",
             "Minggu"]

HIT_NAMES = {
    "TP": "take profit",
    "SL": "stop loss",
    "SO": "stop out (saldo habis, posisi ditutup paksa)",
}

TEXT = {
    "fixed_sl_note": (
        "SL tetap 52,5 pips, belum ada backtest untuk jarak ini "
        "pada kandidat ini, angka historis lama tidak berlaku"),
    "bot_stale": (
        "XAU/USD: market tampaknya tutup hari ini (candle keputusan "
        "terakhir dari {day}), jadi tidak ada setup hari ini. "
        "(Mode paper, strategi belum terbukti.)"),
    "daily_setup": (
        "\n\nSETUP HARIAN XAU/USD {direction} (paper, kandidat "
        "kontrol)\n"
        "Aturan: selalu trade melawan arah kemarin\n"
        "{fixed_sl_note}\n"
        "Entry sekitar: {entry}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}"),
    "bot_no_setup": (
        "XAU/USD {day}: tidak ada setup dari aturan selektif hari "
        "ini. (Mode paper, strategi belum terbukti.)"),
    "bot_both_rules": (
        "\nDua aturan terpicu bersamaan: sinyal lebih kuat dari "
        "biasanya, tapi belum terukur terpisah di backtest"),
    "bot_setup": (
        "SETUP XAU/USD {direction} (paper)\n"
        "Aturan terpicu: {rules}\n"
        "{confidence}\n"
        "Zona entry: {entry_low}–{entry_high}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}\n"
        "Risk:reward 1:{risk_reward}\n"
        "Berlaku sampai: {valid_until}\n"
        "Invalidasi: {invalidation}\n"
        "Catatan: strategi belum terbukti menang; ini pengumpulan "
        "bukti forward, bukan saran keuangan."),
    "whale_long_crowd": "ramai long dan masih menambah",
    "whale_short_crowd": "ramai short dan masih menambah",
    "whale_setup": (
        "SETUP XAU/USD {direction} (paper, versi {label}, "
        "eksperimental)\n"
        "Kandidat: whale_fade_donchian\n"
        "Pausnya: fund besar {crowd} menurut laporan posisi "
        "{report_date} (net {net}, berubah {change} dalam 4 "
        "minggu). Versi ini justru mengambil arah berlawanan saat "
        "posisi paus terlalu ramai.\n"
        "{fixed_sl_note}\n"
        "Entry sekitar: {entry}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}\n"
        "Risk:reward 1:1,5, berlaku sampai akhir hari server\n"
        "Portofolio versi {label} terpisah, mulai $10, aturan "
        "broker realistis lot minimum 0,01. Ini pengumpulan bukti "
        "forward, bukan saran keuangan."),
    "rr_default": "1:1,5",
    "rr_bollinger": "1:1",
    "hourly_meta": (
        "SETUP XAU/USD {direction} (paper)\n"
        "Kandidat: {candidate} (sinyal {reason})\n"
        "Keyakinan model: {prob} peluang trade ini untung menurut "
        "model. {fixed_sl_note}\n"
        "Entry sekitar: {entry}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}\n"
        "Risk:reward {rr}, berlaku sampai akhir hari server\n"
        "Catatan: strategi belum terbukti menang; pengumpulan bukti "
        "forward, bukan saran keuangan."),
    "lower_news_history": (
        "Setup ini lolos saringan berita: entry tidak berada di "
        "jendela pengumuman besar Amerika, dan posisi versi ini "
        "ditutup sebelum pengumuman besar berikutnya.\n"
        "Analisis AI: peluang {prob} trade seperti ini untung, "
        "dinilai dari pola setup serupa di masa lalu. AI tidak tahu "
        "apakah take profit akan kena.\n"
        "{fixed_sl_note}. Saringan berita sendiri belum terbukti "
        "membantu, ini yang sedang diuji.\n"),
    "lower_next_event": (
        "Pengumuman besar berikutnya: {name}, {when} {tz_label}.\n"),
    "lower_calendar_stale": (
        "Catatan: kalender berita hampir habis masa berlakunya, "
        "saringan ini mungkin melewatkan pengumuman yang belum "
        "tercatat.\n"),
    "lower_ai_history": (
        "Analisis AI: peluang {prob} trade seperti ini untung, "
        "dinilai dari pola setup serupa di masa lalu. AI tidak tahu "
        "apakah take profit akan kena.\n"
        "{fixed_sl_note}\n"),
    "lower_raw_history": (
        "SL tetap 52,5 pips. Keyakinan historis dengan SL ini: "
        "menang {win_rate}% dari {n_trades} trade backtest "
        "2014-2023, rata-rata {expectancy}R per trade (negatif, "
        "belum terbukti menang)\n"),
    "lower_setup": (
        "SETUP XAU/USD {direction} (paper, versi {label}, "
        "eksperimental)\n"
        "Kandidat: {candidate}\n"
        "{history}"
        "Entry sekitar: {entry}\n"
        "Stop loss: {stop_loss}\n"
        "Take profit: {take_profit}\n"
        "{lot_line}\n"
        "Risk:reward 1:{risk_reward}, berlaku sampai akhir hari "
        "server\n"
        "Portofolio versi {label} terpisah, mulai $10, aturan "
        "broker realistis lot minimum 0,01. Ini pengumpulan bukti "
        "forward, bukan saran keuangan."),
    "compact_title": "🟡 XAU/USD | SETUP BARU (paper)",
    "compact_valid": "Berlaku: akhir hari server",
    "compact_risk": "Risiko",
    "compact_opposite": "LONG & SHORT dibuka di harga sama",
    "compact_negative": "Semua backtest NEGATIF",
    "compact_no_backtest": "Belum ada backtest SL tetap untuk kandidat AI/berita",
    "compact_footer": "Paper, belum terbukti menang, bukan saran keuangan",
    "compact_wiped": "Saldo habis di {price}, SEBELUM SL {sl} tersentuh",
    "compact_ai": "AI {prob}",
    "compact_news": "AI {prob} + saringan berita",
    "compact_strategy": "Strategi",
    "compact_win": "Menang",
    "compact_trades": "Trade",
    "compact_fixed_sl": "SL tetap 52,5 pips",
    "compact_ai_note": "AI menilai pola serupa, tidak tahu apakah take profit akan kena",
    "compact_news_event": "Lolos saringan berita, pengumuman berikutnya {name} {when} {tz}",
    "compact_calendar_stale": "Kalender berita hampir habis, saringan mungkin melewatkan pengumuman",
    "compact_unproven": "Belum ada backtest SL tetap, belum terbukti",
    "compact_margin": "Margin belum dimodelkan, jangan ditiru uang sungguhan",
    "compact_daily_control": "Kontrol harian, melawan arah kemarin",
    "compact_whale_note": "Paus {crowd}, laporan {report_date}, net {net}, berubah {change} dalam 4 minggu, versi ini melawan keramaian itu",
    "compact_rules": "Aturan terpicu: {rules}",
    "daily_title": "📕 HASIL XAU/USD (paper)",
    "daily_none": "Tidak ada trade selesai hari ini",
    "daily_alllose": "Semua {direction} kalah ({n} trade, {pnl})",
    "daily_summary": "{n} trade selesai, {wins} menang, hasil {pnl}",
    "daily_version": "Versi",
    "daily_entry": "Entry",
    "daily_result": "Hasil",
    "daily_trade": "Trade",
    "daily_win": "Menang",
    "daily_balance": "Saldo",
    "daily_total": "Total",
    "daily_capital": "Modal",
    "daily_dead": "💀 = stop-out / saldo habis, versi berhenti",
    "daily_pending": "{pending} trade belum bisa dinilai, data belum lengkap",
    "daily_footer": "⚠️ Paper, belum terbukti menang, margin belum dimodelkan, bukan saran keuangan",
    "daily_totals": "Total saldo {balance} dari modal total {capital}",
    "daily_lot": "Lot",
    "daily_pips": "Pips",
    "daily_cost": "Biaya spread 0,20 + slippage 0,05 per sisi sudah dikurangi",
    "lot_line": (
        "Lot: {lot} lot (risiko sampai stop loss {risk_money}, "
        "{risk_pct}% saldo; saldo habis bila harga melawan sampai "
        "{stop_out_price})"),
    "lot_line_covered": ", stop loss tercapai sebelum saldo habis",
    "hit_message": (
        "Setup versi {label} kena {name} (paper)\n"
        "Kandidat: {candidate} {direction}, entry {entry}, "
        "{name} {level}\n"
        "Hasil kira-kira: {pips} pips, {result_r}R, "
        "{sign}{money}"),
    "hit_both": (
        "Satu candle menyentuh TP dan level rugi sekaligus, "
        "dihitung kena level rugi seperti penilaian resmi."),
    "hit_footer": (
        "Hasil resmi tetap di laporan market close 04:05 WIB."),
    "counts": (
        "{n} trade, menang {wins}{rate}, kalah {losses}"
        "{draw_text}, total {total_r}R"),
    "counts_draw": ", seri {draws}",
    "settle_title": "Statistik paper XAU/USD, market close {day}",
    "settle_lot_today": " Lot hari ini: {shown} lot.",
    "settle_dead": (
        " Status: habis, versi ini berhenti dan tidak mengambil "
        "setup baru."),
    "settle_version": (
        "Versi {label}: hari ini {counts_today}, {pips} pips hari "
        "ini, hasil hari ini {sign}{pnl}.{lot_text} Portofolio "
        "saya {start} menjadi {equity} ({change_sign}{change})."
        "{dead_text} Total sejak mulai: {counts_total}."),
    "settle_pending": (
        "{pending} trade belum bisa dinilai karena data harga "
        "sesudahnya belum lengkap."),
    "settle_footer": (
        "Tiap versi portofolio simulasi sendiri, mulai {start} "
        "menuju target {target}, dengan aturan broker realistis: "
        "lot minimum 0,01 dan kelipatan 0,01, target risiko 20% "
        "saldo tetapi lot minimum membuat risiko nyata bisa jauh "
        "di atas itu, posisi ditutup paksa bila floating loss "
        "menghabiskan saldo (stop out). Biaya spread 0,20 plus "
        "slippage 0,05 per sisi sudah dikurangi. 1R artinya untung "
        "atau rugi sebesar jarak entry ke stop loss, dan 1 pip "
        "artinya harga emas bergerak 0,10 dolar. Ini paper trade, "
        "bukan uang sungguhan."),
    "loss_title": "Evaluasi mingguan trade yang rugi (paper):",
    "loss_empty": (
        "Tidak ada trade rugi minggu ini, jadi tidak ada yang "
        "dianalisis."),
    "loss_names_item": "versi {label} {candidate}",
    "loss_group": (
        "- {day_name} {date}: {names}: {direction} entry {entry}, "
        "rugi {money}. Sebabnya: {explain}"),
    "loss_group_note": (
        "  Catatan: {n} trade ini entry dan arahnya sama, jadi "
        "sebenarnya satu gerakan harga yang sama dan buktinya "
        "dihitung 1 kejadian, bukan {n}."),
    "loss_pattern": (
        "Pola berulang sampai minggu ini: dari {events} kejadian "
        "rugi unik sejak analisis ini mulai dicatat, penyebab "
        "terbanyak adalah {label}, {count} kali ({share})."),
    "loss_threshold": (
        "Penyebab itu sudah mencapai ambang bukti. Langkah "
        "berikutnya: buat versi perbaikan terpisah untuk diuji "
        "paper, versi lama tetap jalan sebagai pembanding, dan "
        "minta keputusan Bos sebelum versi perbaikan itu jalan."),
    "loss_update_rule": (
        "Aturan perbarui: strategi tidak diubah minggu ini hanya "
        "karena rugi minggu ini, karena mengubah arah mengikuti "
        "minggu kemarin biasanya cuma mengejar harga yang sudah "
        "lewat. Analisis tiap rugi dicatat dan dihitung polanya. "
        "Bila satu penyebab berulang minimal 10 kejadian unik, "
        "minimal 40% dari semua kejadian rugi unik, dan total "
        "kejadian rugi unik sudah minimal 20, penyebab itu "
        "dibuatkan versi perbaikan terpisah untuk diuji paper "
        "sementara versi lama tetap jalan sebagai pembanding."),
    "loss_midweek": (
        "Evaluasi loss mingguan berikutnya di akhir minggu market, "
        "pada laporan Sabtu 04:05 WIB."),
    "explain_when_minutes": "kira-kira {minutes} menit sesudah entry",
    "explain_when_soon": "tidak lama sesudah entry",
    "explain_favorable": "sempat searah {mfe} pips",
    "explain_barely": "hampir tidak sempat bergerak searah",
    "explain_moved_up": "naik",
    "explain_moved_down": "turun",
    "explain_stop_out": (
        "saldo habis sebelum stop loss tercapai. Harga melawan "
        "{adverse} pips saja sudah menghabiskan saldo, karena lot "
        "minimum 0,01 terlalu besar untuk saldo versi ini. Ini "
        "pelajaran ukuran risiko, bukan bukti sinyalnya salah "
        "arah."),
    "explain_false_stop": (
        "kena stop loss dulu, sesudah itu harga justru sampai ke "
        "target di hari yang sama. Arahnya akhirnya benar, yang "
        "bermasalah jarak stop loss yang terlalu dekat atau entry "
        "terlalu awal. Sebelum kena stop, harga {favorable}."),
    "explain_near_tp_reversal": (
        "sempat hampir sampai target, searah {mfe} pips dari "
        "target {target_pips} pips, lalu berbalik sampai stop "
        "loss. Targetnya mungkin terlalu jauh untuk gerakan hari "
        "itu."),
    "explain_gave_back": (
        "sempat untung searah {mfe} pips, lalu berbalik sampai "
        "stop loss. Gerakan awalnya tidak berlanjut."),
    "explain_wrong_direction_against_day": (
        "arahnya salah dan melawan gerakan hari itu. Harga cuma "
        "{favorable}, lalu melawan sampai stop loss {when}. Hari "
        "itu emas {moved} {day_move} pips, jadi posisi {direction} "
        "ini melawan arus hari itu. Sesudah kena stop harga tidak "
        "sampai target, jadi ini bukan sekadar stop loss "
        "kekecilan."),
    "explain_wrong_direction": (
        "arahnya salah sejak awal. Harga cuma {favorable}, lalu "
        "melawan sampai stop loss {when}, dan sesudah itu tidak "
        "sampai target. Sinyalnya tidak diikuti harga."),
    "explain_no_follow_through": (
        "tidak sampai target dan ditutup rugi di market close. "
        "Harga {favorable}, tetapi gerakannya tidak cukup jauh "
        "sebelum hari berakhir."),
    "explain_news_exit": (
        "ditutup sebelum pengumuman besar sesuai aturan versi "
        "berita, saat posisi sedang rugi. Harga {favorable}."),
    "explain_reversal": (
        "harga berbalik sesudah entry. Harga {favorable} sebelum "
        "kena stop loss {when}."),
}
