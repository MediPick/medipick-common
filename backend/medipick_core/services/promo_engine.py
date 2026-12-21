"""
MediPick Core — Canonical Promotions, Priority Scoring & Anti-Zero Price Engine.

Single source of truth shared by `medipick-customer-backend` (OTC checkout) and
`medipick-pharmacy-backend` (campaign validation + prescription quote discounts).

Core invariants:
1. NMRA / Ethical Exclusion: Prescription-only (POM) items (`requires_prescription=True`)
   are excluded from automatic commercial OTC shelf promotions.
2. Non-Stackable Single Winner: At most ONE promotion applies per order/quote.
3. Priority Scoring: Highest effective LKR savings -> Specificity
   (`happy_hour` > `category`/`chronic_care` > `order_tier` > `storewide`)
   -> Earliest expiry -> Most recently created.
4. Zero & Negative Floor Protection:
   - Percent discounts capped at 1%..80%.
   - Flat LKR discounts require `minOrderValue >= discountValue + 100` LKR.
   - Final payable total is strictly >= LKR 1.00 (never 0 or negative).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

from medipick_core.exceptions import MediPickException
from medipick_core.utils.timeutil import LOCAL_TZ, as_aware, utcnow

MAX_PERCENT_DISCOUNT = 80.0
MIN_PAYABLE_TOTAL_LKR = 1.0
FLAT_MIN_SPEND_BUFFER_LKR = 100.0

SPECIFICITY_RANK: dict[str, int] = {
    "happy_hour": 4,
    "category": 3,
    "chronic_care": 3,
    "order_tier": 2,
    "storewide": 1,
}


def _norm_cat(raw: object) -> str:
    text = str(raw or "").strip().lower().replace("&", "and")
    return "".join(ch for ch in text if ch.isalnum())


def _parse_hhmm(raw: object) -> time | None:
    text = str(raw or "").strip().upper()
    if not text:
        return None
    for fmt in ("%H:%M", "%I:%M %p", "%I:%M%p", "%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def is_promo_expired(valid_until: date | None, now: datetime | None = None) -> bool:
    if valid_until is None:
        return False
    today_local = as_aware(now or utcnow()).astimezone(LOCAL_TZ).date()
    return valid_until < today_local


def is_within_happy_hour(meta: dict[str, Any], now: datetime | None = None) -> bool:
    start_t = _parse_hhmm(meta.get("happyHourStart"))
    end_t = _parse_hhmm(meta.get("happyHourEnd"))
    if start_t is None or end_t is None:
        return True
    cur_t = as_aware(now or utcnow()).astimezone(LOCAL_TZ).time()
    if start_t <= end_t:
        return start_t <= cur_t <= end_t
    # Overnight window (e.g. 22:00 - 02:00)
    return cur_t >= start_t or cur_t <= end_t


def validate_promotion_rules(
    discount_type: str,
    discount_value: float,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Enforce commercial & anti-zero guardrails when creating or updating a promotion."""
    meta = metadata or {}
    val = float(discount_value)
    if val <= 0:
        raise MediPickException("VALIDATION_ERROR", 400, "Discount value must be greater than 0.")
    if discount_type == "percent":
        if val > MAX_PERCENT_DISCOUNT:
            raise MediPickException(
                "VALIDATION_ERROR",
                400,
                f"Percentage discount cannot exceed {int(MAX_PERCENT_DISCOUNT)}% (protects against LKR 0 pricing).",
                {"discountValue": f"Must be between 1% and {int(MAX_PERCENT_DISCOUNT)}%."},
            )
    elif discount_type == "flat":
        min_spend = meta.get("minOrderValue")
        min_required = round(val + FLAT_MIN_SPEND_BUFFER_LKR, 2)
        if min_spend is None or float(min_spend) < min_required:
            raise MediPickException(
                "VALIDATION_ERROR",
                400,
                f"Flat LKR {val:,.0f} OFF promotions require a minimum spend of at least LKR {min_required:,.0f} "
                f"so order totals can never drop to LKR 0 or negative.",
                {"minOrderValue": f"Must be at least LKR {min_required:,.0f}."},
            )
    max_cap = meta.get("maxDiscountCap")
    if max_cap is not None and float(max_cap) <= 0:
        raise MediPickException("VALIDATION_ERROR", 400, "Maximum discount cap must be greater than LKR 0.")


def compute_quote_promo_discount(
    promo: Any,
    subtotal: float,
    *,
    now: datetime | None = None,
) -> float:
    """
    Validate a promo code against a pharmacist quote subtotal and return the
    safe LKR discount (enforcing expiry, happy-hour window, minOrderValue,
    maxDiscountCap, and >= LKR 1.00 final payable floor).
    """
    ref = as_aware(now or utcnow())
    if not getattr(promo, "is_active", False):
        raise MediPickException("PROMO_INACTIVE", 400, f"Promo code {promo.code} is paused or inactive.")
    if is_promo_expired(getattr(promo, "valid_until", None), ref):
        raise MediPickException("PROMO_EXPIRED", 400, f"Promo code {promo.code} has expired.")

    meta = getattr(promo, "promo_metadata", None) or {}
    campaign_type = str(meta.get("campaignType") or "storewide").lower()
    if campaign_type == "happy_hour" and not is_within_happy_hour(meta, ref):
        raise MediPickException(
            "PROMO_OUTSIDE_HOURS",
            400,
            f"Promo code {promo.code} is only active during Happy Hour "
            f"({meta.get('happyHourStart', '')}–{meta.get('happyHourEnd', '')}).",
        )

    min_spend = meta.get("minOrderValue")
    if min_spend is not None and subtotal < float(min_spend):
        raise MediPickException(
            "PROMO_MIN_SPEND_NOT_MET",
            400,
            f"Promo code {promo.code} requires a minimum order of LKR {float(min_spend):,.2f}.",
        )

    val = float(promo.discount_value)
    if promo.discount_type == "percent":
        discount = round(subtotal * val / 100.0, 2)
        max_cap = meta.get("maxDiscountCap")
        if max_cap is not None:
            discount = min(discount, round(float(max_cap), 2))
    else:
        discount = round(val, 2)

    # Strict anti-zero / anti-negative floor: final payable total must remain >= LKR 1.00
    max_allowed = max(0.0, round(subtotal - MIN_PAYABLE_TOTAL_LKR, 2))
    discount = min(discount, max_allowed)
    return round(discount, 2)


@dataclass(frozen=True)
class OtcLineInput:
    line_subtotal: float
    category: str | None = None
    requires_prescription: bool = False


@dataclass(frozen=True)
class PromoEvaluationResult:
    promo: Any | None
    discount_amount: float
    final_total: float


def evaluate_best_otc_promotion(
    promos: list[Any],
    lines: list[OtcLineInput],
    *,
    now: datetime | None = None,
) -> PromoEvaluationResult:
    """
    Evaluate all active branch promotions against an OTC cart and return the
    single highest-priority winning promotion (non-stackable) with strict
    anti-zero / anti-negative price floor protection.
    """
    ref = as_aware(now or utcnow())
    total_subtotal = round(sum(max(0.0, float(ln.line_subtotal)) for ln in lines), 2)
    otc_lines = [ln for ln in lines if not ln.requires_prescription and ln.line_subtotal > 0]
    otc_subtotal = round(sum(float(ln.line_subtotal) for ln in otc_lines), 2)

    if not promos or otc_subtotal <= MIN_PAYABLE_TOTAL_LKR:
        return PromoEvaluationResult(promo=None, discount_amount=0.0, final_total=total_subtotal)

    best_key: tuple[float, int, date, datetime] | None = None
    best_promo: Any | None = None
    best_discount = 0.0

    for p in promos:
        if not getattr(p, "is_active", False):
            continue
        valid_until = getattr(p, "valid_until", None)
        if is_promo_expired(valid_until, ref):
            continue

        meta = getattr(p, "promo_metadata", None) or {}
        ctype = str(meta.get("campaignType") or "storewide").lower()
        if ctype == "happy_hour" and not is_within_happy_hour(meta, ref):
            continue

        # Determine eligible OTC subtotal for this campaign scope
        if ctype == "category" and meta.get("targetCategory"):
            target_norm = _norm_cat(meta.get("targetCategory"))
            eligible_sub = sum(
                float(ln.line_subtotal) for ln in otc_lines if _norm_cat(ln.category) == target_norm
            )
        elif ctype == "chronic_care":
            eligible_sub = sum(
                float(ln.line_subtotal) for ln in otc_lines if _norm_cat(ln.category) == "chronic"
            )
        else:
            eligible_sub = otc_subtotal

        eligible_sub = round(eligible_sub, 2)
        if eligible_sub <= 0:
            continue

        min_spend = meta.get("minOrderValue")
        if min_spend is not None and otc_subtotal < float(min_spend):
            continue

        val = float(p.discount_value)
        if p.discount_type == "percent":
            if val <= 0 or val > MAX_PERCENT_DISCOUNT:
                continue
            raw_disc = round(eligible_sub * val / 100.0, 2)
            max_cap = meta.get("maxDiscountCap")
            if max_cap is not None:
                raw_disc = min(raw_disc, round(float(max_cap), 2))
        else:
            # Flat discount requires strict min_spend > val (or at least subtotal > val + 1)
            if min_spend is not None and float(min_spend) <= val:
                continue
            if eligible_sub <= val:
                continue
            raw_disc = round(val, 2)

        # Anti-zero / anti-negative floor: total must stay >= LKR 1.00
        max_safe = max(0.0, round(total_subtotal - MIN_PAYABLE_TOTAL_LKR, 2))
        eff_disc = round(min(raw_disc, max_safe), 2)
        if eff_disc <= 0:
            continue

        spec_rank = SPECIFICITY_RANK.get(ctype, 1)
        # Earlier expiry preferred (use negative ordinal or far future for no expiry)
        exp_sort = valid_until or date(9999, 12, 31)
        created = as_aware(getattr(p, "created_at", ref))

        # Maximize: eff_disc, spec_rank; minimize exp_sort; maximize created
        # Compare tuple cleanly
        if best_key is None or (
            (eff_disc > best_key[0])
            or (eff_disc == best_key[0] and spec_rank > best_key[1])
            or (eff_disc == best_key[0] and spec_rank == best_key[1] and exp_sort < best_key[2])
            or (
                eff_disc == best_key[0]
                and spec_rank == best_key[1]
                and exp_sort == best_key[2]
                and created > best_key[3]
            )
        ):
            best_key = (eff_disc, spec_rank, exp_sort, created)
            best_promo = p
            best_discount = eff_disc

    final_total = round(max(MIN_PAYABLE_TOTAL_LKR if total_subtotal > 0 else 0.0, total_subtotal - best_discount), 2)
    return PromoEvaluationResult(promo=best_promo, discount_amount=best_discount, final_total=final_total)
