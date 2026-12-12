# فاز ۰۱ — نتایج خط مبنا

## محیط و اجرای پروژه

| بررسی | فرمان یا روش | نتیجهٔ مشاهده‌شده |
|---|---|---|
| Docker در شروع | `docker compose up --build -d` و بررسی context | Compose v5.8.1 موجود بود. Docker Desktop متوقف بود و pipe موتور وجود نداشت. بررسی خارج از سندباکس نبود pipe لینوکسی را هم تأیید کرد. |
| Compose پس از راه‌اندازی Docker Desktop | `docker compose up --build -d` | موتور Linux نسخهٔ 29.10.1 و هر دو سرویس بالا آمدند. Build از cache استفاده کرد و Dockerfile محلی Frontend حاوی workaround Rollup بود. |
| نسخهٔ ثبت‌شدهٔ Dockerfile | `git show HEAD:frontend/Dockerfile \| docker build --progress plain --file - ./frontend` | ساخت در `npm run build` با `MODULE_NOT_FOUND` برای `@rollup/rollup-linux-x64-musl` شکست خورد. این آزمون، تفاوت checkout ثبت‌شده و درخت کاری قابل‌اجرا را نشان می‌دهد. |
| Backend مستقیم | `GET http://localhost:8000/api/health` | ۲۰۰ و `{"status":"ok"}`. |
| Frontend و proxy | `GET http://localhost:5173/` و `GET /api/health` روی همان origin | به‌ترتیب ۲۰۰ HTML و ۲۰۰ JSON. HTTPX برای localhost با `trust_env=False` اجرا شد. |
| suite بک‌اند | `docker compose run --rm --no-deps backend python -m pytest -q` | ۱۴ تست موفق، ۲٫۱۵ ثانیه. Autouse fixture آستانه را به ۲ ساعت تغییر می‌دهد. تست فعلی آخر هفته را طبق تقویم پیش‌فرض کد می‌سنجد. |
| suite فرانت‌اند | `docker build --target build --tag bazarcheh-phase01-frontend-test ./frontend`، سپس `docker run --rm bazarcheh-phase01-frontend-test npm test` | Vitest 2.1.9، ۵ تست در ۲ فایل موفق، ۲٫۹۳ ثانیه. |
| آپلود HTTP | multipart به `/api/analyze?now=2026-08-24T07%3A00%3A00Z` از ۵۱۷۳ | ۲۰۰. با فرافکنی پیام‌ها به پنج کلید CLI، کل پاسخ دقیقاً با JSON Compose برابر بود. |
| نمونهٔ دقیق CLI در README | `python -m app.cli analyze --input /data/input.csv --output /data/out.json --now 2026-10-26T10:30:00Z` از طریق Compose و mount موقت یک کپی از export توسعه به عنوان `input.csv` | exit 0، ۶۱۷ ردیف، ۵۹۷ یکتا و ۵۱ فوری در زمان نمونهٔ README. |
| پاسخ نامعتبر API | TestClient با فایل خالی، هدر اشتباه، بایت نامعتبر، `now=not-a-date` و `now=NaT` | هر پنج مورد ۴۰۰. دریافت معیوب در CSV دارای هدر معتبر، به صورت سطری حذف می‌شود. |
| نبود LLM | URL خاموش در CLI و API | تحلیل با Keyword و `severity_hint` انجام شد. `POST /api/draft` از origin داشبورد به مسیر موجود رسید و ۵۰۰ داد. |
| اتصال LLM | HTTPX MockTransport با endpoint ساختگی و مدل `audit-mock` | مسیر `/v1/chat/completions`، مدل در payload و فراخوانی برای پیام اصلی تأیید شدند. endpoint زنده یا کیفیت مدل واقعی تأیید نشده است. مصرف سهمیهٔ واقعی صفر. |

## خروجی قابل مقایسه

زمان مرجع هر دو فایل JSON همان زمان export توسعه، `2026-08-24T07:00:00Z`، و ورودی فقط `messages_sample.csv` است. Mount اضافهٔ `/audit` خروجی را به پوشهٔ گزارش منتقل کرد.

```bash
docker compose run --rm --no-deps -v "<reports/phase-01>:/audit" backend python -m app.cli analyze --input /data/messages_sample.csv --output /audit/baseline-cli-compose.json --now 2026-08-24T07:00:00Z
docker compose run --rm --no-deps -e URGENT_SLA_BUSINESS_HOURS=2 -v "<reports/phase-01>:/audit" backend python -m app.cli analyze --input /data/messages_sample.csv --output /audit/baseline-cli-two-hours.json --now 2026-08-24T07:00:00Z
```

| معیار | Compose با ۲۴ ساعت | همان کد با override دو ساعت |
|---|---:|---:|
| ردیف خروجی CLI | ۶۱۷ | ۶۱۷ |
| پیام یکتا | ۵۹۷ | ۵۹۷ |
| ارسال مجدد | ۲۰ | ۲۰ |
| دسته‌های شمارش‌شده | ۵۹۷ | ۵۹۷ |
| پیام فوری | ۱۰ | ۲۱ |

تفکیک دسته‌ها در هر دو اجرا یکسان است. `delivery=159`، `payment=105`، `refund=67`، `product_quality=48`، `account=51`، `other=167`. پاسخ API روی ۶۱۷ ردیف حفظ‌شده ۴۰۶ زمان پاسخِ قابل تفسیر، ۱۴۳ راهنمای high و ۳۳۴ شمارهٔ سفارش برگرداند. هشت فیلد اضافی API عبارت‌اند از `answered_at`، `body`، `channel`، `customer_id`، `received_at`، `severity`، `severity_hint` و `subject`.

- [خروجی کامل Compose](baseline-cli-compose.json) — SHA-256 `2be0eb9ad6dba1ea6954e91a7df62268053a69baa9b4efb136680b0042b673f2`
- [خروجی کامل با override](baseline-cli-two-hours.json) — SHA-256 `17775bdb3bfb48a9cd7dad0fc75e00e212e26a76837f7d8a1a71eaadc657e004`

### محاسبهٔ مستقل روی دادهٔ توسعه

یک محاسبهٔ مستقل، تاریخ‌های شمسی را با تقویم Persian در ICU/Node تبدیل کرد، ساعت شمسی بدون offset را تهران فرض کرد، ۲۶ تعطیلی README و تقویم هفتگی تیم را اعمال کرد و با همان کلید dedup فعلی و `severity_hint` به ۶۳۲ پیام یکتا، ۵۳ ردیف واجد رسیدگی و ۳۰ مورد رسیده به ۱۲۰ دقیقه رسید. ملاک پاسخ، زمان ثبت‌شدهٔ پیام اصلی تا `now` بود. این مقایسه خطاهای قطعی محاسبات را تحت فرض‌های مشخص جدا می‌کند. کیفیت semantic دسته یا شدت را نمی‌سنجد.

| نسخه | اشتراک با محاسبهٔ مستقل | موارد از دست‌رفته | موارد اضافه |
|---|---:|---:|---:|
| Compose ۲۴ ساعت | ۱۰ | ۲۰ | ۰ |
| override دو ساعت با همان تقویم معیوب | ۲۱ | ۹ | ۰ |

### مرورگر

Edge headless و Playwright، origin واقعی ۵۱۷۳ و ساعت ثابت `2026-10-26T10:30:01Z` در مرورگر. برای بازتولید آمار development، زمان export به‌صورت override فرم وارد شد. بارگذاری بدون override درخواست `/api/analyze` بدون پارامتر `now` فرستاد.

- سند ۲۰۰، عنوان `Bazarcheh Support Triage`، `lang=en`، جهت کلی LTR. جهت محاسبه‌شدهٔ سلول نمونهٔ انگلیسی LTR بود.
- آپلود توسعه ۵۹۷ پیام یکتا، ۱۰ فوری، ۱۰ `attention-row` و ۲۰۰ سطر جدول نشان داد. شمارش و درصدهای شش دسته با JSON همان اجرا سازگار بودند.
- در CSV ساختگی هفت‌پیامی، `Anew` و سپس `Zold` در صف آمدند. `Zold` یک روز قبل‌تر دریافت شده بود. `Soon` با شدت high و یک ساعت زمان کاری سپری‌شده دیده نشد.
- مقدار ردیف‌ها `Anew=-18630` و `Zold=-20070` بود. پس از پیشبرد ساعت مرورگر به‌اندازهٔ ۶۱ ثانیه هر دو مقدار ثابت ماندند و صفر درخواست API تازه ثبت شد.
- در CSV تک‌دسته‌ای، API شمارش `{"delivery":1}` را داد و کامپوننت با `Cannot read properties of undefined (reading 'toLocaleString')` از کار افتاد.

### اجرای کنترل‌شدهٔ LLM

سه ردیف ساختگی، دو پیام اصلی و یک ارسال مجدد؛ آزمایش با جایگزین‌کردن transport و حفظ تولید payload و parser واقعی.

| پاسخ endpoint ساختگی | درخواست‌ها | نتیجه |
|---|---:|---|
| دو پاسخ معتبر `payment/high` | ۲ | هر سه ردیف `payment`، با `severity=""` از CSV و بدون فوریت. |
| متن نامعتبر JSON یا دستهٔ خارج از فهرست | ۲ | هر سه ردیف `other`. قاعدهٔ Keyword فراخوانی نشد. |
| JSON به شکل `[]` | ۱ | `AttributeError` و توقف کل تحلیل. |
| Severity خارج از فهرست | ۲ | دسته پذیرفته شد و severity مدل در خروجی دیده نشد. اعتبارسنجی severity در parser وجود ندارد. |
| ۴۲۹، ۵۰۳ یا timeout | ۱ برای هر سناریو | `HTTPStatusError` یا `ReadTimeout` به فراخواننده رسید. Retry و ادامهٔ ردیف‌ها مشاهده نشد. |

برای اندازهٔ دادهٔ توسعه، مسیر فعلی پس از همین ingest و dedup به‌صورت برآورد کد برای ۵۹۷ پیام اصلی تا ۵۹۷ فراخوانی طبقه‌بندی در اجرای موفق دارد. API می‌تواند برای هر فوریِ فاقد cache یک درخواست Draft دیگر اضافه کند. این برآورد است و اندازه‌گیری سهمیه یا زمان سرویس واقعی نیست. شواهد سطری، نمونه‌های کوچک و موارد تعلیقی در [گزارش باگ‌ها](bug-report.md) ثبت شده‌اند.

در تست مکمل با یک پیامِ سررسیده و MockTransport، آپلود اول بدون کلیک دو درخواست `classify, draft` و آپلود دوم با همان CSV و یک دقیقه اختلاف در `now` یک درخواست تازهٔ `classify` ایجاد کرد. Draft از قبل در cache بود. هر دو پاسخ تحلیل HTTP ۲۰۰ بودند.
