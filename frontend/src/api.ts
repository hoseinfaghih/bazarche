import type { AnalyzeResult, Draft } from './types';

export async function analyze(file: File, now?: string): Promise<AnalyzeResult> {
  const form = new FormData();
  form.append('file', file);
  const qs = now ? `?now=${encodeURIComponent(now)}` : '';
  let res: Response;
  try {
    res = await fetch(`/api/analyze${qs}`, { method: 'POST', body: form });
  } catch {
    throw new Error('ارتباط با سرور برقرار نشد. دوباره تلاش کنید.');
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const detail = typeof body?.detail === 'string' ? body.detail : '';
    if (res.status === 413) throw new Error('حجم فایل از حد مجاز بارگذاری بیشتر است.');
    if (detail === 'uploaded file is empty') throw new Error('فایل انتخاب‌شده خالی است.');
    if (detail === 'CSV header has no usable support export schema') {
      throw new Error('سرستون‌های فایل با قالب خروجی پشتیبانی سازگار نیستند.');
    }
    if (detail.startsWith("'utf-8' codec")) throw new Error('فایل CSV را با کدگذاری UTF-8 ذخیره کنید.');
    throw new Error(`تحلیل فایل انجام نشد (${res.status}).${detail ? ` ${detail}` : ''}`);
  }
  return res.json().catch(() => { throw new Error('پاسخ سرور قابل خواندن نیست.'); });
}

export async function requestDraft(m: {
  message_id: string;
  customer_id: string;
  subject: string;
  body: string;
}): Promise<Draft> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 10_000);
  try {
    const res = await fetch('/api/draft', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(m),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error('درخواست پیش‌نویس ناموفق بود.');
    const data: Partial<Draft> | null = await res.json();
    if (!data || data.message_id !== m.message_id || (data.language !== 'fa' && data.language !== 'en')
      || typeof data.blocked !== 'boolean' || typeof data.draft !== 'string'
      || !Array.isArray(data.warnings) || !data.warnings.every((warning) => typeof warning === 'string')) {
      throw new Error('پاسخ پیش‌نویس نامعتبر است.');
    }
    return data as Draft;
  } catch (error) {
    if (controller.signal.aborted) throw new Error('مهلت دریافت پیش‌نویس تمام شد.');
    throw error;
  } finally {
    window.clearTimeout(timer);
  }
}
