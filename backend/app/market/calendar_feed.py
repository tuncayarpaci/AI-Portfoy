from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.db.database import utc_now_iso

logger = logging.getLogger(__name__)

VALID_CALENDAR_SCOPES: frozenset[str] = frozenset({"all", "TR", "US"})

# Fed FOMC holds 8 scheduled meetings per year (Jan, Mar, May, Jun, Jul, Sep, Nov, Dec)
_FOMC_MONTHS: frozenset[int] = frozenset({1, 3, 5, 6, 7, 9, 11, 12})


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def _next_business_day(d: date) -> date:
    """Shift Saturday/Sunday to the following Monday."""
    wd = d.weekday()
    if wd == 5:
        return d + timedelta(days=2)
    if wd == 6:
        return d + timedelta(days=1)
    return d


def _nth_weekday_of_month(year: int, month: int, weekday: int, nth: int) -> date:
    """Return the nth occurrence (1-indexed) of weekday (0=Mon..6=Sun) in year/month."""
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + (nth - 1) * 7)


def _iter_months(start_date: date, end_date: date) -> list[tuple[int, int]]:
    months: list[tuple[int, int]] = []
    y, m = start_date.year, start_date.month
    while (y, m) <= (end_date.year, end_date.month):
        months.append((y, m))
        if m == 12:
            y += 1
            m = 1
        else:
            m += 1
    return months


def _format_tufe_value(macro: dict[str, Any] | None) -> str | None:
    if not macro or not isinstance(macro, dict):
        return None
    yoy = macro.get("tufe_yoy_pct")
    mom = macro.get("tufe_mom_pct")
    if yoy is None and mom is None:
        return None
    parts: list[str] = []
    if yoy is not None:
        parts.append(f"%{float(yoy):.2f} Yıllık")
    if mom is not None:
        parts.append(f"%{float(mom):.2f} Aylık")
    return " / ".join(parts)


def build_economic_calendar(
    scope: str = "all",
    today: date | None = None,
    macro_summary: dict[str, Any] | None = None,
    past_days: int = 7,
    future_days: int = 45,
) -> list[dict[str, Any]]:
    """Generate deterministic high-impact (3-star) TR & US macro calendar events for [-7d, +45d]."""
    ref_today = today or _utc_today()
    win_start = ref_today - timedelta(days=max(0, past_days))
    win_end = ref_today + timedelta(days=max(0, future_days))

    # Scan one extra month on each side so weekend-shifted dates near month edges are never missed
    scan_start = win_start - timedelta(days=10)
    scan_end = win_end + timedelta(days=10)

    tufe_live_str = _format_tufe_value(macro_summary)
    events: list[dict[str, Any]] = []

    for year, month in _iter_months(scan_start, scan_end):
        # 1. TÜİK Aylık/Yıllık TÜFE (Enflasyon) — 3rd of each month, shifted to next business day
        if scope in ("all", "TR"):
            tufe_date = _next_business_day(date(year, month, 3))
            if win_start <= tufe_date <= win_end:
                is_released = tufe_date <= ref_today
                events.append(
                    {
                        "id": f"tr-tufe-{tufe_date.isoformat()}",
                        "date": tufe_date.isoformat(),
                        "time_tr": "10:00",
                        "country": "TR",
                        "currency": "TRY",
                        "title_tr": "TÜİK Aylık/Yıllık TÜFE (Enflasyon)",
                        "importance": 3,
                        "actual": tufe_live_str if is_released else None,
                        "forecast": None,
                        "previous": tufe_live_str if not is_released else None,
                        "status": "RELEASED" if is_released else "UPCOMING",
                        "impact_hint_tr": "Beklenti üzeri enflasyon BIST ve TL faiz beklentilerinde oynaklık yaratabilir.",
                    }
                )

            # 2. TCMB PPK Faiz Kararı — 3rd Thursday of each month
            ppk_date = _nth_weekday_of_month(year, month, weekday=3, nth=3)
            if win_start <= ppk_date <= win_end:
                is_released = ppk_date <= ref_today
                events.append(
                    {
                        "id": f"tr-ppk-{ppk_date.isoformat()}",
                        "date": ppk_date.isoformat(),
                        "time_tr": "14:00",
                        "country": "TR",
                        "currency": "TRY",
                        "title_tr": "TCMB PPK Faiz Kararı",
                        "importance": 3,
                        "actual": None,
                        "forecast": None,
                        "previous": None,
                        "status": "RELEASED" if is_released else "UPCOMING",
                        "impact_hint_tr": "Politika faizi kararı TL mevduat, BIST bankacılık ve USD/TRY üzerinde doğrudan etkilidir.",
                    }
                )

        if scope in ("all", "US"):
            # 3. ABD Tarım Dışı İstihdam (NFP) — 1st Friday of each month
            nfp_date = _nth_weekday_of_month(year, month, weekday=4, nth=1)
            if win_start <= nfp_date <= win_end:
                is_released = nfp_date <= ref_today
                events.append(
                    {
                        "id": f"us-nfp-{nfp_date.isoformat()}",
                        "date": nfp_date.isoformat(),
                        "time_tr": "15:30",
                        "country": "US",
                        "currency": "USD",
                        "title_tr": "ABD Tarım Dışı İstihdam (NFP)",
                        "importance": 3,
                        "actual": None,
                        "forecast": None,
                        "previous": None,
                        "status": "RELEASED" if is_released else "UPCOMING",
                        "impact_hint_tr": "Güçlü istihdam Fed faiz indirim beklentilerini öteleyip Altın ve ABD hisselerini baskılayabilir.",
                    }
                )

            # 4. ABD TÜFE (CPI) — 12th of each month, shifted to next business day
            cpi_date = _next_business_day(date(year, month, 12))
            if win_start <= cpi_date <= win_end:
                is_released = cpi_date <= ref_today
                events.append(
                    {
                        "id": f"us-cpi-{cpi_date.isoformat()}",
                        "date": cpi_date.isoformat(),
                        "time_tr": "15:30",
                        "country": "US",
                        "currency": "USD",
                        "title_tr": "ABD TÜFE (CPI) Enflasyon",
                        "importance": 3,
                        "actual": None,
                        "forecast": None,
                        "previous": None,
                        "status": "RELEASED" if is_released else "UPCOMING",
                        "impact_hint_tr": "ABD enflasyon sürprizi DXY, Ons Altın, kripto ve Nasdaq üzerinde yüksek oynaklık üretir.",
                    }
                )

            # 5. Fed FOMC Faiz Kararı — 3rd Wednesday of scheduled FOMC months
            if month in _FOMC_MONTHS:
                fomc_date = _nth_weekday_of_month(year, month, weekday=2, nth=3)
                if win_start <= fomc_date <= win_end:
                    is_released = fomc_date <= ref_today
                    events.append(
                        {
                            "id": f"us-fomc-{fomc_date.isoformat()}",
                            "date": fomc_date.isoformat(),
                            "time_tr": "21:00",
                            "country": "US",
                            "currency": "USD",
                            "title_tr": "Fed FOMC Faiz Kararı",
                            "importance": 3,
                            "actual": None,
                            "forecast": None,
                            "previous": None,
                            "status": "RELEASED" if is_released else "UPCOMING",
                            "impact_hint_tr": "Fed faiz kararı ve Powell açıklamaları küresel risk iştahını, Altın ve Bitcoin'i yönlendirir.",
                        }
                    )

    # Sort chronologically by date, then time_tr, then id
    events.sort(key=lambda e: (e["date"], e["time_tr"], e["id"]))
    return events


async def get_economic_calendar_response(
    scope: str = "all",
    fundamentals_service: Any = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Build API payload for GET /api/market/calendar enriched with live TCMB TUFE when available."""
    macro: dict[str, Any] | None = None
    if fundamentals_service is not None:
        try:
            allow_fetch = bool(getattr(fundamentals_service.settings, "enable_live_feeds", False))
            fetched = await fundamentals_service.get_macro_summary(allow_fetch=allow_fetch)
            if isinstance(fetched, dict):
                macro = fetched
        except Exception as exc:
            logger.debug("Calendar macro enrichment skipped: %s", exc)

    events = build_economic_calendar(
        scope=scope,
        today=today,
        macro_summary=macro,
    )
    return {
        "scope": scope,
        "count": len(events),
        "updated_at": utc_now_iso(),
        "events": events,
    }
