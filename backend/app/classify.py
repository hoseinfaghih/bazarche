"""Hybrid category and severity assessment with a deterministic fallback."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter

import httpx
import pandas as pd

from .classification_cache import ClassificationCache, cache_key
from .config import SEVERITIES, Settings
from .dedup import normalize_body
from .llm import Classification, LLMClient, Usage

KEYWORDS: dict[str, tuple[str, ...]] = {
    "refund": (
        "refund", "money back", "bargasht", "pas bedid",
        "مرجوع", "بازگشت وجه", "برگشت پول", "پول برنگشته", "استرداد", "عودت",
    ),
    "payment": (
        "payment", "paid", "charged", "card", "wallet", "invoice", "factor", "pardakht",
        "پرداخت", "برداشت", "کارت", "کیف پول", "فاکتور", "تراکنش", "درگاه",
    ),
    "delivery": (
        "delivery", "deliver", "arrive", "arrived", "shipping", "courier", "tracking", "package", "parcel",
        "tahvil", "ersal", "post",
        "ارسال", "تحویل", "مرسوله", "پیک", "بسته", "پست", "کد رهگیری",
    ),
    "product_quality": (
        "broken", "damaged", "defective", "quality", "fake", "not working", "wrong item",
        "different item", "manual", "install", "colour", "color", "kharab", "rang", "taviz",
        "خراب", "شکسته", "کیفیت", "معیوب", "تقلبی", "کار نمی", "رنگ", "لک", "راهنما",
        "نصب", "مشخصات", "تعویض", "بو ",
    ),
    "account": (
        "account", "password", "login", "log in", "sign in", "otp", "hesab", "ramz",
        "حساب", "رمز", "ورود", "پسورد", "کد تایید", "شماره موبایل",
    ),
}

CATEGORY_ORDER: tuple[str, ...] = ("refund", "payment", "account", "product_quality", "delivery")


def classify_keywords(subject: str, body: str) -> str:
    """Unchanged category baseline from the starter."""
    text = f"{subject} {body}".lower()
    for category in CATEGORY_ORDER:
        if any(word in text for word in KEYWORDS[category]):
            return category
    return "other"


_HIGH = {
    "payment": re.compile(
        r"\b(?:i (?:was|got) (?:charged|debited) (?:twice|two times)|(?:charged|debited) twice for the same "
        r"(?:order|purchase)|double (?:charge|charged)|unauthorized (?:charge|transaction)|"
        r"do ?bar az (?:hesabam|kartam) kam shod(?:e)?)\b"
        r"|(?:(?:دو بار|دوبار) از (?:حساب|کارت)(?:م| من)?|"
        r"از (?:حساب|کارت)(?:م| من)? (?:دو بار|دوبار)) (?:کم|برداشت|کسر) شد"
        r"|برداشت (?:غیرمجاز|تکراری)|(?:برداشت|تراکنش).{0,75}(?:من انجام نداد|بدون اجازه[ٔ‌ی ]* من)"
    ),
    "account": re.compile(
        r"\b(?:someone (?:else )?(?:logged into|accessed) my account|my account was hacked"
        r"|unauthorized access to my account|login from an unknown device)\b"
        r"|(?:حسابم هک شده|ورود غیرمجاز به حسابم|ورود.{0,30}دستگاه ناشناس.{0,15}ثبت|"
        r"(?:رمز|ایمیل|شماره موبایل) حسابم بدون اجازه (?:عوض|تغییر داده) شد)"
    ),
    "delivery": re.compile(
        r"(?:\b(?:marked|listed|shown|shows|says|status)\b.{0,30}\bdelivered\b.{0,85}"
        r"(?:\b(?:never|not|didn.t)\s+(?:receive|arrive|received)|nothing (?:has )?arrived|"
        r"\b(?:but|still)\b.{0,15}\bmissing))"
        r"|\bdelivered\b.{0,30}\b(?:wrong|different) address\b"
        r"|(?:تحویل شده|تحویل‌شده|تحویل خورده).{0,55}(?:نرسیده|دریافت نکردم)"
        r"|(?:آدرس دیگه|آدرس دیگر|آدرس اشتباه).{0,35}تحویل داده شده"
        r"|tahvil zade.{0,45}(?:naresid|nareseid)|peyk nayomad\w*.{0,50}status shode delivered"
    ),
    "product_quality": re.compile(
        r"\b(?:started (?:smoking|sparking)|(?:caught|on) fire|electric shock|"
        r"(?:swollen|swelling|bulging) battery|battery (?:swelled|bulged))\b"
        r"|(?:جرقه (?:زد|می‌زند|می زند)|آتش گرفت|دود کرد|برق‌گرفتگی|برق گرفت|باتری.{0,50}باد کرده)"
    ),
}
_HYPOTHETICAL = re.compile(
    r"\b(?:if|what if|whether|hypothetical|example|was not|wasn't|not an|not a)\b"
    r"|(?:اگر|اگه|مثلاً|مثلا|فرض کنید|جرقه نزد|دود نکرد|هک نشده)"
)
_RESOLVED = re.compile(
    r"\b(?:resolved now|already fixed|no longer an issue|it turned out)\b"
    r"|(?:حل شد|رفع شد|اشتباه از من بود)"
)
_EXACT = {
    "where is my parcel": Classification("delivery", "medium"),
    "where is my package": Classification("delivery", "medium"),
    "my parcel is late": Classification("delivery", "medium"),
    "بسته من کجاست": Classification("delivery", "medium"),
    "i want a refund": Classification("refund", "medium"),
    "please issue a refund": Classification("refund", "medium"),
    "می‌خوام پولم رو پس بگیرم": Classification("refund", "medium"),
    "i forgot my password": Classification("account", "medium"),
    "رمز عبورم را فراموش کردم": Classification("account", "medium"),
    "the item arrived broken": Classification("product_quality", "medium"),
    "do you sell gift vouchers": Classification("other", "low"),
}
_HIGH_EXACT = {
    "i was charged twice": "payment",
    "i was charged twice for the same order": "payment",
    "دو بار از حسابم کم شد": "payment",
    "dobar az hesabam kam shod": "payment",
    "someone else logged into my account": "account",
    "حسابم هک شده": "account",
    "my parcel was marked delivered but i never received it": "delivery",
    "the charger started sparking": "product_quality",
}
_INFORMATION = re.compile(
    r"^(?:do you sell|what (?:is|are) your|how much (?:is|does)|can i (?:buy|order)|"
    r"سلام.{0,20}آیا|آیا|هزینه ارسال|aya )"
)
_REFUND_REQUEST = re.compile(
    r"\b(?:i (?:want|need|request) (?:a refund|my money back)|please (?:refund|return my money)"
    r"|money back|bargasht pool|kala ro pas (?:bedam|bedid))\b"
    r"|(?:پولم رو پس|پولم را پس|پولش برگرده|وجه را برگردانید|درخواست استرداد)"
)
_DELIVERY_REQUEST = re.compile(
    r"\b(?:where is my (?:parcel|package|order)|where my (?:parcel|package) is|"
    r"tell me where my (?:parcel|package|order) is|tracking number)\b"
    r"|(?:بسته.{0,15}کجاست|کد رهگیری|sefaresham koja)"
)
_ACCOUNT_REQUEST = re.compile(
    r"\b(?:restore (?:my )?access|fix my login)\b|(?:اول مشکل ورود|دسترسی.{0,20}برگردانید)"
)
_PRODUCT_ISSUE = re.compile(
    r"\b(?:parts? (?:are|is|was|were) missing|signs? of use)\b"
    r"|(?:آثار استفاده|قطعه.{0,30}(?:توی بسته نبود|ناقص)|محتویات ناقص)"
)
_CONFIRMED_LOSS = re.compile(r"(?:declared lost|carrier confirmed.{0,30}loss|گم شده|مفقود شده)")
_SIGNIFICANT_VALUE = re.compile(r"(?:expensive|high[- ]value|گران[‌ -]?قیمت)")
_INFORMATIONAL_RETURN = re.compile(r"^(?:hi[ ,]+)?(?:if|agar|اگه|اگر).{0,100}(?:pas bedam|return|مرجوع)")
_BATCH_BYTES = 16_384


@dataclass(frozen=True)
class Assessment:
    result: Classification
    source: str
    fallback_reason: str | None = None


def _clear_rule(body: str) -> Classification | None:
    text = normalize_body(body).rstrip(".?!؟")
    if category := _HIGH_EXACT.get(text):
        return Classification(category, "high")
    return _EXACT.get(text)


def classify_fallback(subject: str, body: str) -> Classification:
    """Infer severity from described events even if the hint disagrees."""
    text = normalize_body(body or subject)
    if clear := _clear_rule(text):
        return clear
    risk = next((name for name, pattern in _HIGH.items() if pattern.search(text)), None)
    if not risk and _CONFIRMED_LOSS.search(text) and _SIGNIFICANT_VALUE.search(f"{subject.lower()} {text}"):
        risk = "delivery"
    category = classify_keywords("", text)
    if _REFUND_REQUEST.search(text):
        category = "refund"
    elif _DELIVERY_REQUEST.search(text):
        category = "delivery"
    elif _ACCOUNT_REQUEST.search(text):
        category = "account"
    elif risk is not None:
        category = risk
    elif _PRODUCT_ISSUE.search(text):
        category = "product_quality"
    elif category == "other":
        category = classify_keywords(subject, body)

    if _RESOLVED.search(text) or _INFORMATION.search(text) or _INFORMATIONAL_RETURN.search(text) or not text:
        severity = "low"
    elif risk and not _HYPOTHETICAL.search(text):
        severity = "high"
    else:
        severity = "medium" if category != "other" else "low"
    return Classification(category, severity)


def _batches(
    pending: dict[str, dict[str, str]], batch_size: int,
) -> Iterator[list[tuple[str, dict[str, str]]]]:
    batch: list[tuple[str, dict[str, str]]] = []
    size = 0
    for key, payload in pending.items():
        row_size = _payload_size(payload)
        if batch and (len(batch) == batch_size or size + row_size > _BATCH_BYTES):
            yield batch
            batch, size = [], 0
        batch.append((key, payload))
        size += row_size
    if batch:
        yield batch


def _payload_size(payload: dict[str, str]) -> int:
    # Reserve room for the generated ID and delimiters for each encoded row.
    return len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) + 32


def _model_assessments(
    pending: dict[str, dict[str, str]], settings: Settings, usage: Usage,
) -> tuple[dict[str, Assessment], bool]:
    assessments = {}
    cache_failure = False
    cache = None
    try:
        cache = ClassificationCache(
            settings.llm_cache_path or Path.home() / ".cache" / "bazarcheh" / "classification.sqlite3"
        )
    except (OSError, sqlite3.Error):
        cache_failure = True

    try:
        if cache is not None:
            try:
                for key in pending:
                    if hit := cache.get(key):
                        assessments[key] = Assessment(hit, "cache")
            except sqlite3.Error:
                cache_failure = True
        remaining = {key: value for key, value in pending.items() if key not in assessments}
        if not remaining:
            return assessments, cache_failure

        model = LLMClient(settings)
        stop_reason = None
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            for batch in _batches(remaining, max(1, min(64, settings.llm_batch_size))):
                if stop_reason:
                    for key, payload in batch:
                        assessments[key] = _fallback(payload, stop_reason)
                    continue
                ids = {f"m{index}": key for index, (key, _) in enumerate(batch, 1)}
                messages = [{"id": item_id, **remaining[key]} for item_id, key in ids.items()]
                result = model.classify_batch(client, messages, usage)
                stop_reason = result.stop_reason
                validated = {ids[item_id]: label for item_id, label in result.predictions.items()}
                assessments.update({key: Assessment(label, "llm") for key, label in validated.items()})
                for item_id, reason in result.errors.items():
                    key = ids[item_id]
                    assessments[key] = _fallback(remaining[key], reason)
                if cache is not None and validated:
                    try:
                        cache.put(validated)
                    except sqlite3.Error:
                        cache_failure = True
        return assessments, cache_failure
    finally:
        if cache is not None:
            cache.close()


def _fallback(payload: dict[str, str], reason: str) -> Assessment:
    return Assessment(classify_fallback(payload["subject"], payload["body"]), "fallback", reason)


def classify_messages(df: pd.DataFrame, settings: Settings) -> tuple[pd.Series, dict]:
    """Return one assessment per original row, with non-content diagnostics."""
    started = perf_counter()
    assessments = {}
    pending: dict[str, dict[str, str]] = {}
    row_keys = {}
    usage = Usage()
    for row in df.itertuples():
        if clear := _clear_rule(row.body):
            assessments[row.Index] = Assessment(clear, "rules")
            continue
        payload = {"subject": row.subject, "body": row.body}
        if row.severity_hint in SEVERITIES:
            payload["severity_hint"] = row.severity_hint
        if not settings.llm_base_url:
            assessments[row.Index] = _fallback(payload, "llm_not_configured")
        elif _payload_size(payload) > _BATCH_BYTES:
            assessments[row.Index] = _fallback(payload, "message_exceeds_batch_budget")
        else:
            key = cache_key(payload, settings)
            pending[key] = payload
            row_keys[row.Index] = key

    cache_failure = False
    if pending:
        results, cache_failure = _model_assessments(pending, settings, usage)
        assessments.update({index: results[key] for index, key in row_keys.items()})
    stats = {
        **asdict(usage),
        "sources": dict(Counter(item.source for item in assessments.values())),
        "fallback_reasons": dict(Counter(
            item.fallback_reason for item in assessments.values() if item.fallback_reason
        )),
        "cache_unavailable": cache_failure,
        "elapsed_seconds": round(perf_counter() - started, 6),
    }
    return pd.Series(assessments, dtype=object).reindex(df.index), stats
