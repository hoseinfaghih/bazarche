import { CATEGORIES, type Category } from '../types';
import { formatCategory, formatDisplayPercent, formatNumber, formatPercent } from '../format';

interface Props {
  counts: Partial<Record<Category, number>>;
  total: number;
}

export default function CategoryBreakdown({ counts, total }: Props) {
  return (
    <section className="card">
      <h2>دسته‌بندی پیام‌ها</h2>
      <ul className="breakdown">
        {CATEGORIES.map((cat) => {
          const count = counts[cat] ?? 0;
          const pct = formatPercent(count, total);
          return (
            <li key={cat}>
              <span className="cat-name">{formatCategory(cat)}</span>
              <span className="bar" aria-hidden="true">
                <span className="bar-fill" style={{ width: pct }} />
              </span>
              <span className="cat-count">{formatNumber(count)}</span>
              <span className="cat-pct">{formatDisplayPercent(count, total)}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
