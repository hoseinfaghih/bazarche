import { formatNumber } from '../format';
import type { DataWarning } from '../types';

const descriptions: Record<string, string> = {
  malformed_csv_record: 'ساختار ردیف CSV معیوب است',
  unexpected_field_count: 'تعداد فیلدهای ردیف با سرستون‌ها هم‌خوان نیست',
  missing_message_id: 'شناسهٔ پیام خالی است',
  duplicate_message_id: 'شناسهٔ پیام در چند ردیف تکرار شده است',
  missing_customer_id: 'شناسهٔ مشتری خالی است',
  missing_channel: 'کانال پیام خالی است',
  missing_body: 'متن پیام خالی است',
  missing_received_at: 'زمان دریافت ثبت نشده است',
  invalid_received_at: 'زمان دریافت نامعتبر است',
  invalid_answered_at: 'زمان پاسخ نامعتبر است',
  unverifiable_answered_at: 'اعتبار زمان پاسخ قابل بررسی نیست',
  answer_before_receipt: 'زمان پاسخ پیش از دریافت ثبت شده است',
  invalid_severity_hint: 'راهنمای شدت نامعتبر است',
  invalid_order_ref: 'شماره سفارش ستون نامعتبر است',
  order_ref_conflict: 'شماره‌های سفارش در ستون و متن متفاوت‌اند',
  multiple_order_refs_in_body: 'متن چند شماره سفارش دارد',
};

function describe(code: string): string {
  if (code.startsWith('missing_column_')) return 'ستون لازم در فایل وجود ندارد';
  if (code.startsWith('duplicate_column_')) return 'نام ستون در فایل تکرار شده است';
  return descriptions[code] ?? 'هشدار اعتبارسنجی داده';
}

export default function DataWarnings({ warnings }: { warnings: DataWarning[] }) {
  if (!warnings.length) return null;

  const groups = new Map<string, Set<number>>();
  for (const warning of warnings) {
    if (!groups.has(warning.code)) groups.set(warning.code, new Set());
    groups.get(warning.code)!.add(warning.source_row);
  }

  return (
    <details className="notice data-warnings">
      <summary>{formatNumber(warnings.length)} هشدار داده · تحلیل انجام شد</summary>
      <ul>
        {Array.from(groups, ([code, rows]) => (
          <li key={code}>
            {describe(code)}
            {code.includes('_column_') && <> <code dir="ltr">{code.split('_column_')[1]}</code></>}
            <span className="muted"> · ردیف {Array.from(rows, formatNumber).join('، ')}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
