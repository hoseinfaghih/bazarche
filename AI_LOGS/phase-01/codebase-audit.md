# فاز ۰۱ — ممیزی ساختار و جریان اجرا

مرجع ممیزی [README](../../README.md) است. ممیزی روی درخت کاری موجود انجام شد. در آغاز، `frontend/Dockerfile` تغییر محلی برای نصب Rollup مخصوص Alpine داشت و فایل خالی `docker` در ریشه untracked بود. هر دو جزو وضعیت اولیه‌اند. پوشهٔ گزارش تنها تغییر این فاز در مخزن است.

## جریان داده

```text
CSV → load_messages → extract_order_ref → mark_duplicates
    → classify_messages (فقط پیام‌های اصلی)
    → is_urgent (فقط پیام اصلی و با severity_hint)
    → build_report → CLI JSON / API JSON با جزئیات بیشتر
                                      ↳ در API، پیش‌تولید draft با LLM روشن
مرورگر → UploadForm → api.analyze → App → آمار، صف و جدول
```

### Backend

| فایل | مسئولیت و اتصال |
|---|---|
| [app/__init__.py](../../backend/app/__init__.py) | بستهٔ Python را تعریف می‌کند. |
| [api.py:24](../../backend/app/api.py#L24) | `health` سلامت HTTP را نشان می‌دهد. `analyze_upload` فایل multipart و `now` را می‌گیرد و خطاهای `ValueError` را به ۴۰۰ تبدیل می‌کند. `DraftRequest` و `draft_reply` قرارداد جداگانهٔ Draft را به `generate` وصل می‌کنند. CORS در سطح برنامه تعریف شده است. |
| [cli.py:16](../../backend/app/cli.py#L16) | `_build_parser` فرمان `analyze` و آرگومان‌ها را تعریف می‌کند. `main` خط لولهٔ مشترک را اجرا می‌کند و JSON UTF-8 می‌نویسد. |
| [analysis.py:19](../../backend/app/analysis.py#L19) | `parse_now` زمان مرجع را به UTC می‌برد و `_iso` زمان نمایشی را سریال می‌کند. `enrich` شمارهٔ سفارش، نگاشت تکراری، دسته و فوریت را اضافه می‌کند. `build_report` دسته‌ها را روی پیام‌های اصلی می‌شمرد و همهٔ ردیف‌های بارگذاری‌شده را در خروجی می‌گذارد. `analyze` ترتیب مراحل و پیش‌تولید اختیاری Draft را کنترل می‌کند. |
| [ingest.py:9](../../backend/app/ingest.py#L9) | `COLUMNS` هر ۹ ستون را الزامی می‌داند. `load_messages` CSV را با pandas به متن می‌خواند، متادیتا را پاک‌سازی می‌کند و سطر فاقد شناسه یا تاریخ دریافت قابل‌تفسیر را کنار می‌گذارد. `parse_timestamps` از ISO-8601 و UTC استفاده می‌کند. |
| [dedup.py:12](../../backend/app/dedup.py#L12) | `normalize_body` از Unicode NFC، یکسان‌سازی فاصله و lower استفاده می‌کند. `dedup_key` مشتری و بدنه را ترکیب می‌کند. `mark_duplicates` زودترین پیام را با ترتیب فایل در حالت تساوی به عنوان اصلی انتخاب می‌کند. |
| [orders.py:6](../../backend/app/orders.py#L6) | `find_order_ref` اولین تطابق ASCII را پیدا می‌کند. `extract_order_ref` اول ستون و بعد بدنه را می‌گردد. |
| [sla.py:6](../../backend/app/sla.py#L6) | `is_business_day` دوشنبه تا جمعه را انتخاب می‌کند. `business_hours_between` اشتراک بازه با شیفت ۰۹–۱۷ UTC را جمع می‌زند. تعطیلات در کد وجود ندارند. |
| [urgency.py:11](../../backend/app/urgency.py#L11) | `is_urgent` راهنمای شدت، وضعیت پاسخ در زمان مرجع و آستانهٔ SLA را ترکیب می‌کند. حذف تکراری‌ها در `enrich` انجام می‌شود. |
| [classify.py:9](../../backend/app/classify.py#L9) | `classify_keywords` با تطابق زیررشته و ترتیب ثابت دسته را انتخاب می‌کند. `classify_messages` بدون URL از همان قواعد استفاده می‌کند و در حالت LLM تنها دسته را از پاسخ می‌گیرد. |
| [llm.py:11](../../backend/app/llm.py#L11) | `MessageToClassify` و `Classification` دادهٔ ورودی و خروجی هستند. `LLMClient._complete` برای هر پیام اصلی یک POST همگام به `/chat/completions` می‌زند. `classify` خروجی را به شناسهٔ ورودی وصل می‌کند. `complete_text` مسیر Draft است. نام متغیر `batch` در فراخواننده صرفاً یک لیست است. |
| [drafts.py:9](../../backend/app/drafts.py#L9) | `build_prompt` prompt ساده می‌سازد. `generate` خروجی را با کلید شناسهٔ پیام در حافظه نگه می‌دارد. `prefetch` هنگام آپلود برای پیام‌های فوری تلاش می‌کند. بررسی این بخش برای ثبت انطباق README انجام شد. |
| [config.py:7](../../backend/app/config.py#L7) | `CATEGORIES` شش مقدار مجاز را تعریف می‌کند. `Settings` و `get_settings` تنظیمات محیط را در هر اجرا می‌خوانند. |

### Frontend

| فایل | مسئولیت و اتصال |
|---|---|
| [index.html](../../frontend/index.html)، [main.tsx](../../frontend/src/main.tsx)، [styles.css](../../frontend/src/styles.css) | سند HTML انگلیسی، mount کردن React در StrictMode و قواعد نمایشی داشبورد. |
| [App.tsx:10](../../frontend/src/App.tsx#L10)، [api.ts:3](../../frontend/src/api.ts#L3)، [types.ts:1](../../frontend/src/types.ts#L1) | `App` نتیجه و خطای آپلود را نگه می‌دارد. توابع `analyze` و `requestDraft` از API هم‌مبدأ استفاده می‌کنند. `Message`، `AnalyzeResult` و `Draft` ساختار پاسخ را تایپ می‌کنند. |
| [UploadForm.tsx:8](../../frontend/src/components/UploadForm.tsx#L8) | انتخاب CSV، زمان UTC دستی و ارسال فرم. |
| [SummaryTiles.tsx:6](../../frontend/src/components/SummaryTiles.tsx#L6)، [CategoryBreakdown.tsx:9](../../frontend/src/components/CategoryBreakdown.tsx#L9) | نمایش تعداد یکتا و فوری، تعداد و درصد هر دسته. کامپوننت دسته هر شش کلید را مفروض می‌گیرد. |
| [AttentionList.tsx:10](../../frontend/src/components/AttentionList.tsx#L10) | `minutesLeft` اختلاف ساعت دیواری را می‌سنجد. صف از آرایهٔ شناسه‌های فوری به ترتیب API استفاده می‌کند. `onDraft` درخواست Draft و ذخیرهٔ متن پاسخ را کنترل می‌کند. |
| [MessagesTable.tsx:4](../../frontend/src/components/MessagesTable.tsx#L4)، [format.ts:1](../../frontend/src/format.ts#L1) | نمایش نخستین ۲۰۰ پیام، برجسته‌کردن شمارهٔ سفارش، قالب‌بندی نام دسته و تاریخ UTC. `formatPercent` در نمودار فعلی استفاده نمی‌شود. |
| [vite.config.ts:5](../../frontend/vite.config.ts#L5)، [tsconfig.json](../../frontend/tsconfig.json) | Vite، پراکسی توسعه و Vitest/jsdom. TypeScript در حالت strict و بدون emit. |

### اجرا، وابستگی و داده

| بخش | وضعیت و مرجع |
|---|---|
| Compose | [docker-compose.yml:1](../../docker-compose.yml#L1) از دو context محلی build می‌کند. Backend روی ۸۰۰۰ و Nginx روی ۵۱۷۳ در دسترس‌اند. `./data` به `/data` متصل است. `.env` اختیاری است. مقدار صریح ۲۴ ساعت Compose بر مقدار فایل env تقدم دارد. |
| Backend image | [Dockerfile](../../backend/Dockerfile) Python 3.12 slim، نصب [requirements.txt](../../backend/requirements.txt) و اجرای Uvicorn. وابستگی‌های مستقیم FastAPI، Uvicorn، python-multipart، pandas، HTTPX، pytest و AnyIO پین شده‌اند. [.dockerignore](../../backend/.dockerignore) کش‌ها و محیط مجازی را حذف می‌کند. |
| Frontend image | [Dockerfile](../../frontend/Dockerfile) ساخت با Node 20 Alpine و سرو توسط Nginx Alpine. [nginx.conf](../../frontend/nginx.conf) مسیر `/api/` را به Backend می‌فرستد و سقف آپلود ۲۰ MiB و timeout پراکسی ۱۲۰ ثانیه دارد. [package.json](../../frontend/package.json) اسکریپت‌های Vite، TypeScript و Vitest و وابستگی‌ها را تعریف می‌کند. [package-lock.json](../../frontend/package-lock.json) lockfile نسخهٔ ۳ است. [.dockerignore](../../frontend/.dockerignore) و [.gitignore](../../frontend/.gitignore) پوشه‌های build و نصب را کنار می‌گذارند. |
| تنظیمات LLM | [.env.example](../../.env.example) متغیرهای `LLM_BASE_URL`، `LLM_API_KEY` و `LLM_MODEL` را نشان می‌دهد. [config.py:31](../../backend/app/config.py#L31) مدل پیش‌فرض `gpt-4o-mini` و timeout پیش‌فرض ۳۰ ثانیه دارد. فایل `.env` در ریشه موجود نبود. نبود URL مسیر Keyword را فعال می‌کند. |
| داده | [data/README.md](../../data/README.md) mount را توضیح می‌دهد. [dataset-analysis.md](dataset-analysis.md) ساختار دو CSV و محتوای فرادادهٔ export را ثبت می‌کند. |
| آزمون Backend | [pytest.ini](../../backend/pytest.ini) پوشهٔ `tests` و غیرفعال‌بودن کش را مشخص می‌کند. [conftest.py](../../backend/tests/conftest.py) یک fixture چهارپیامی با LLM خاموش و SLA ثابت ۲ ساعت دارد. `test_api` سلامت و آپلود، `test_analysis` شمارش و CLI، `test_dedup` فاصله و هویت مشتری، `test_ingest` ISO/UTC و بدنهٔ چندخطی، `test_orders` شناسهٔ ASCII و `test_sla` شیفت فعلی و بازهٔ خالی را پوشش می‌دهند. |
| آزمون Frontend | [setupTests.ts](../../frontend/src/setupTests.ts) matcherهای jest-dom را می‌آورد. [components.test.tsx](../../frontend/src/components.test.tsx) کاشی و نمودار با همهٔ دسته‌ها را می‌سنجد. [format.test.ts](../../frontend/src/format.test.ts) formatterها را می‌سنجد. مسیر آپلود، صف و ساعت مرورگر در suite موجود پوشش ندارند. |

## شواهد و یادداشت انتقال

- [خط مبنا](baseline-results.md) محیط، فرمان‌ها، خروجی‌ها و محدودهٔ اعتبار هر آزمون را ثبت می‌کند.
- [ماتریس](requirements-matrix.md)، [باگ‌ها](bug-report.md) و [تصمیم‌ها](open-decisions.md) ورودی WRITEUP هستند. در این فاز هیچ قابلیت یا کدی حذف نشد. در بررسی اول، مقایسهٔ رشته‌ای زمان‌ها ۳۶ پاسخ قبل از دریافت نشان داد. چون فرمت‌های تاریخ مخلوط‌اند، آن عدد معتبر نبود و بررسی با تبدیل تقویم تکرار شد.
- این چت منبع تاریخچهٔ تعامل AI است. [خط مبنا](baseline-results.md) فرمان‌ها و شواهد لازم برای بازبینی را نگه می‌دارد. خروجی نهایی `AI_LOGS/` و WRITEUP مربوط به تحویل بعدی هستند.
