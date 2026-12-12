import type { Message } from '../types';
import { formatCategory, formatDate, formatNumber } from '../format';

const MAX_ROWS = 200;

const channelLabels: Record<string, string> = {
  app: 'اپلیکیشن',
  web: 'وب‌سایت',
  web_form: 'فرم وب',
  email: 'ایمیل',
  telegram: 'تلگرام',
  instagram: 'اینستاگرام',
};

function highlightOrders(text: string) {
  return text.split(/(BZ-[0-9۰-۹٠-٩]+)/gi).map((part, index) => (
    index % 2 === 0 ? part : <mark key={index} className="order-ref" dir="ltr">{part}</mark>
  ));
}

interface Props {
  messages: Message[];
  urgentRows: ReadonlySet<number>;
  timezone: string;
}

export default function MessagesTable({ messages, urgentRows, timezone }: Props) {
  const rows = messages.slice(0, MAX_ROWS);
  return (
    <section className="card">
      <h2>پیام‌ها</h2>
      {messages.length > MAX_ROWS && (
        <p className="muted">نمایش {formatNumber(MAX_ROWS)} پیام اول از {formatNumber(messages.length)} پیام</p>
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>شناسه</th><th>دسته</th><th>وضعیت فوری</th><th>سفارش</th>
              <th>کانال</th><th>دریافت</th><th>موضوع</th><th>متن</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.source_row}>
                <td><bdi>{m.message_id || '—'}</bdi></td>
                <td>{formatCategory(m.category)}</td>
                <td>{urgentRows.has(m.source_row) ? 'فوری' : '—'}</td>
                <td><bdi dir="ltr">{m.order_ref ?? '—'}</bdi></td>
                <td><bdi>{channelLabels[m.channel] ?? (m.channel || '—')}</bdi></td>
                <td>{formatDate(m.received_at, timezone)}</td>
                <td dir="auto">{m.subject}</td>
                <td dir="auto" className="body-cell">{highlightOrders(m.body)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
