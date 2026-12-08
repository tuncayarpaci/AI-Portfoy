from __future__ import annotations

import time
from collections import deque
from typing import Any

ASK_RATE_LIMIT_MAX_REQUESTS = 12
ASK_RATE_LIMIT_GLOBAL_MAX_REQUESTS = 40
ASK_RATE_LIMIT_WINDOW_SEC = 60.0
_MAX_RATE_LIMIT_KEYS = 500

SIMULATION_NOTE_TR = (
    "Not: Bu yanıt sanal simülasyon verilerine dayanan salt-okunur analizdir; "
    "yatırım tavsiyesi değildir."
)


class AskRateLimiter:
    """In-memory sliding-window rate limiter (per-client and global safety cap)."""

    def __init__(
        self,
        max_requests: int = ASK_RATE_LIMIT_MAX_REQUESTS,
        window_sec: float = ASK_RATE_LIMIT_WINDOW_SEC,
        global_max_requests: int = ASK_RATE_LIMIT_GLOBAL_MAX_REQUESTS,
    ) -> None:
        self.max_requests = max(1, int(max_requests))
        self.window_sec = max(1.0, float(window_sec))
        self.global_max_requests = max(self.max_requests, int(global_max_requests))
        self._buckets: dict[str, deque[float]] = {}
        self._global_bucket: deque[float] = deque()

    def allow(self, client_key: str, now_mono: float | None = None) -> bool:
        key = (client_key or "global").strip() or "global"
        now = time.monotonic() if now_mono is None else now_mono
        cutoff = now - self.window_sec

        while self._global_bucket and self._global_bucket[0] <= cutoff:
            self._global_bucket.popleft()
        if len(self._global_bucket) >= self.global_max_requests:
            return False

        if key not in self._buckets and len(self._buckets) >= _MAX_RATE_LIMIT_KEYS:
            # Prune expired buckets first
            expired = [k for k, dq in self._buckets.items() if not dq or dq[-1] < cutoff]
            for k in expired:
                self._buckets.pop(k, None)
            if len(self._buckets) >= _MAX_RATE_LIMIT_KEYS:
                oldest_key = next(iter(self._buckets))
                self._buckets.pop(oldest_key, None)

        dq = self._buckets.setdefault(key, deque())
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= self.max_requests:
            return False
        dq.append(now)
        self._global_bucket.append(now)
        return True

    def reset(self) -> None:
        self._buckets.clear()
        self._global_bucket.clear()


def _norm_tr(text: str) -> str:
    return (
        (text or "")
        .replace("İ", "i")
        .replace("I", "ı")
        .lower()
        .strip()
    )


def _has_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(kw in text for kw in keywords)


def answer_question_builtin(
    *,
    question: str,
    user_summary: dict[str, Any],
    ai_summary: dict[str, Any],
    duel_leader: str,
    user_positions: list[dict[str, Any]],
    user_interest_accounts: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    fundamentals_map: dict[str, dict[str, Any]] | None = None,
    kap_items: list[dict[str, Any]] | None = None,
    macro_data: dict[str, Any] | None = None,
    usd_try_rate: float = 0.0,
) -> str:
    """Zero-cost deterministic Turkish portfolio & market assistant backed by live cache/DB data."""
    q = _norm_tr(question)
    fmap = {k.upper(): v for k, v in (fundamentals_map or {}).items()}
    kap_list = kap_items or []
    macro = macro_data or {}

    u_eq = float(user_summary.get("equity_usd") or 0.0)
    u_cash = float(user_summary.get("cash_usd") or 0.0)
    u_ret = float(user_summary.get("total_return_pct") or 0.0)
    a_eq = float(ai_summary.get("equity_usd") or 0.0)
    a_ret = float(ai_summary.get("total_return_pct") or 0.0)
    spread_pct = u_ret - a_ret

    vault_usd, rate_usd = 0.0, 4.5
    vault_try_usd, rate_try = 0.0, 40.0
    for acc in user_interest_accounts or []:
        curr = str(acc.get("currency") or "").upper()
        if curr == "USD":
            vault_usd = float(acc.get("total_usd") or 0.0)
            rate_usd = float(acc.get("annual_rate_pct") or 4.5)
        elif curr == "TRY":
            vault_try_usd = float(acc.get("total_usd") or 0.0)
            rate_try = float(acc.get("annual_rate_pct") or 40.0)

    sections: list[str] = []

    # 1. KAP / haber sorusu
    if _has_any(q, ("kap", "haber", "bildirim", "açıklama", "aciklama", "duyuru")):
        if kap_list:
            lines = ["Son KAP Bildirimleri:"]
            for item in kap_list[:5]:
                sym = str(item.get("symbol") or "").upper()
                dt = str(item.get("published_at") or item.get("fetched_at") or "-")[:10]
                title = str(item.get("title") or "").strip()
                lines.append(f"- {sym} ({dt}): {title}")
            sections.append("\n".join(lines))
        else:
            sections.append(
                "Önbellekte şu anda kayıtlı güncel bir KAP bildirimi bulunmuyor."
            )

    # 2. Faiz / Enflasyon / Makro sorusu
    if _has_any(q, ("faiz", "enflasyon", "tüfe", "tufe", "reel", "kasa", "mevduat", "tahvil", "makro")):
        tufe_yoy = macro.get("tufe_yoy_pct")
        tr_2y = macro.get("tr_bond_2y_pct")
        tr_10y = macro.get("tr_bond_10y_pct")
        period = macro.get("period") or "-"
        lines = [
            "Faiz Kasası & Makro Enflasyon Özeti:",
            f"- TRY Faiz Kasası: ${vault_try_usd:.2f} (Yıllık %{rate_try:.1f}) | USD Faiz Kasası: ${vault_usd:.2f} (Yıllık %{rate_usd:.1f})",
        ]
        if tufe_yoy is not None:
            tufe_val = float(tufe_yoy)
            real_try = rate_try - tufe_val
            yorum = "pozitif reel getiri" if real_try > 0 else "negatif reel getiri (enflasyon altı)"
            lines.append(
                f"- TCMB Yıllık TÜFE ({period}): %{tufe_val:.2f} → TRY Kasa Reel Farkı: {real_try:+.2f} puan ({yorum})."
            )
        else:
            lines.append("- TCMB TÜFE verisi şu anda önbellekte mevcut değil.")
        if tr_2y is not None or tr_10y is not None:
            b2 = f"%{float(tr_2y):.2f}" if tr_2y is not None else "-"
            b10 = f"%{float(tr_10y):.2f}" if tr_10y is not None else "-"
            lines.append(f"- TR Gösterge Tahvil Faizleri: 2Y {b2} | 10Y {b10}")
        sections.append("\n".join(lines))

    # 3. Sen vs YZ / Düello / Lider sorusu
    if _has_any(q, ("yz", "yapay zeka", "yapay zekâ", "düello", "duello", "fark", "lider", "rakip", "karşılaştır", "karsilastir", "yarış", "yaris")):
        leader_tr = {
            "USER": "Sen öndesin",
            "AI": "Yapay Zekâ önde",
            "TIE": "Berabere",
        }.get(duel_leader, duel_leader)
        eq_diff = u_eq - a_eq
        sections.append(
            "Sen vs Yapay Zekâ Düello Özeti:\n"
            f"- Senin Portföyün: ${u_eq:.2f} ({u_ret:+.2f}%)\n"
            f"- Yapay Zekâ Portföyü: ${a_eq:.2f} ({a_ret:+.2f}%)\n"
            f"- Durum: {leader_tr} | Fark: ${eq_diff:+.2f} ({spread_pct:+.2f} puan)."
        )

    # 4. En iyi / en kötü performans sorusu
    if _has_any(q, ("en iyi", "en kötü", "en kotu", "kazanan", "kaybeden", "kâr", "kar", "zarar")):
        if user_positions:
            ranked = sorted(
                user_positions,
                key=lambda p: float(p.get("pnl_pct") or 0.0),
                reverse=True,
            )
            best = ranked[0]
            worst = ranked[-1]
            lines = [
                "Açık Pozisyon Performans Özeti:",
                f"- En iyi: {str(best['symbol']).upper()} ({float(best.get('pnl_pct') or 0.0):+.2f}%, değer ${float(best.get('market_value_usd') or 0.0):.2f})",
            ]
            if len(ranked) > 1:
                lines.append(
                    f"- En zayıf: {str(worst['symbol']).upper()} ({float(worst.get('pnl_pct') or 0.0):+.2f}%, değer ${float(worst.get('market_value_usd') or 0.0):.2f})"
                )
            sections.append("\n".join(lines))
        else:
            sections.append("Şu anda açık pozisyonunuz bulunmadığı için kâr/zarar sıralaması yapılamıyor.")

    # 5. TEFAS / Fon sorusu
    if _has_any(q, ("tefas", "fon", "fonlar")):
        tefas_assets = [
            a for a in (assets or [])
            if str(a.get("asset_type") or "").upper() == "TEFAS_FUND"
        ]
        if tefas_assets:
            lines = ["İzleme Listesindeki TEFAS Fonları:"]
            for a in tefas_assets[:5]:
                sym = str(a["symbol"]).upper()
                fd = fmap.get(sym) or {}
                r1m = fd.get("return_1m_pct")
                r3m = fd.get("return_3m_pct")
                r1y = fd.get("return_1y_pct")
                ret_parts = []
                if r1m is not None:
                    ret_parts.append(f"1A {float(r1m):+.1f}%")
                if r3m is not None:
                    ret_parts.append(f"3A {float(r3m):+.1f}%")
                if r1y is not None:
                    ret_parts.append(f"1Y {float(r1y):+.1f}%")
                ret_str = " | ".join(ret_parts) if ret_parts else "dönem getirisi önbellekte yok"
                p_loc = float(a.get("price_local") or 0.0)
                lines.append(f"- {sym}: {p_loc:.4f} TRY ({ret_str})")
            sections.append("\n".join(lines))
        else:
            sections.append("İzleme listenizde şu anda TEFAS fonu görünmüyor; Keşfet bölümünden popüler TEFAS fonlarını inceleyebilirsiniz.")

    # 6. Genel portföy / pozisyon özeti (veya hiçbir özel kategori eşleşmediyse)
    if not sections or _has_any(q, ("portföy", "portfoy", "pozisyon", "dağılım", "dagilim", "nakit", "özet", "ozet", "durum")):
        lines = [
            "Portföy Genel Özeti:",
            f"- Toplam Değer: ${u_eq:.2f} ({u_ret:+.2f}%) | Serbest Nakit: ${u_cash:.2f} | Açık Pozisyon: {len(user_positions)}",
            f"- Faiz Kasaları: USD=${vault_usd:.2f} (%{rate_usd:.1f}), TRY=${vault_try_usd:.2f} (%{rate_try:.1f})",
        ]
        if usd_try_rate > 0:
            lines.append(f"- Güncel USD/TRY Kuru: {usd_try_rate:.4f}")
        if user_positions:
            top_pos = sorted(
                user_positions,
                key=lambda p: float(p.get("market_value_usd") or 0.0),
                reverse=True,
            )[:4]
            pos_str = ", ".join(
                f"{str(p['symbol']).upper()} (${float(p.get('market_value_usd') or 0.0):.2f}, {float(p.get('pnl_pct') or 0.0):+.1f}%)"
                for p in top_pos
            )
            lines.append(f"- Öne Çıkan Pozisyonlar: {pos_str}")
        if macro.get("tufe_yoy_pct") is not None:
            lines.append(f"- TCMB Yıllık TÜFE: %{float(macro['tufe_yoy_pct']):.2f}")
        sections.append("\n".join(lines))

    sections.append(SIMULATION_NOTE_TR)
    return "\n\n".join(sections)
