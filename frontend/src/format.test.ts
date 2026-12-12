import { formatPercent, formatCategory, formatDate, formatNumber } from './format';

describe('format helpers', () => {
  it('formats percentages', () => {
    expect(formatPercent(1, 4)).toBe('25.0%');
    expect(formatPercent(0, 0)).toBe('0.0%');
  });
  it('formats category labels', () => {
    expect(formatCategory('product_quality')).toBe('کیفیت کالا');
    expect(formatNumber(7)).toBe('۷');
  });
  it('formats dates', () => {
    expect(formatDate('2024-03-01T10:15:00Z', 'Asia/Tehran')).toContain('۱۳:۴۵');
    expect(formatDate(null, 'Asia/Tehran')).toBe('نامشخص');
  });
});
