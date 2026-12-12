import type { Category } from './types';

const categories: Record<Category, string> = {
  delivery: 'ارسال و تحویل',
  payment: 'پرداخت',
  refund: 'بازگشت وجه',
  product_quality: 'کیفیت کالا',
  account: 'حساب کاربری',
  other: 'سایر',
};

const numbers = new Intl.NumberFormat('fa-IR');
const percentages = new Intl.NumberFormat('fa-IR', { style: 'percent', maximumFractionDigits: 1 });
const dateFormats = new Map<string, Intl.DateTimeFormat>();

export function formatNumber(value: number): string {
  return numbers.format(value);
}

export function formatPercent(part: number, total: number): string {
  if (!total) return '0.0%';
  return `${((part / total) * 100).toFixed(1)}%`;
}

export function formatDisplayPercent(part: number, total: number): string {
  return percentages.format(total ? part / total : 0);
}

export function formatCategory(cat: Category): string {
  return categories[cat];
}

export function formatDate(iso: string | null, timezone: string): string {
  if (!iso) return 'نامشخص';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return 'نامشخص';
  let formatter = dateFormats.get(timezone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat('fa-IR', {
      timeZone: timezone, year: 'numeric', month: 'short', day: 'numeric',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    });
    dateFormats.set(timezone, formatter);
  }
  return formatter.format(d);
}
