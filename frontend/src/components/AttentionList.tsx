import type { AttentionRow } from '../sla';
import { formatDate, formatNumber } from '../format';
import DraftReply from './DraftReply';

interface Props {
  rows: AttentionRow[];
  timezone: string;
  unknownCount: number;
}

function describe(minutes: number | null): string {
  if (minutes === null) return 'زمان نامشخص';
  if (minutes === 0) return 'مهلت به پایان رسیده';
  return minutes > 0
    ? `${formatNumber(minutes)} دقیقهٔ کاری باقی‌مانده`
    : `${formatNumber(-minutes)} دقیقهٔ کاری تأخیر`;
}

export default function AttentionList({ rows, timezone, unknownCount }: Props) {
  return (
    <section className="card attention-panel" aria-labelledby="attention-title">
      <h2 id="attention-title">نیازمند رسیدگی <span className="muted">({formatNumber(rows.length)})</span></h2>
      {unknownCount > 0 && (
        <p className="notice" role="status">
          زمان دریافت {formatNumber(unknownCount)} پیام نامشخص است. فوریت این پیام‌ها قابل محاسبه نیست.
        </p>
      )}
      {rows.length === 0 ? (
        <p className="muted">در حال حاضر پیامی نیازمند رسیدگی نیست.</p>
      ) : (
        <ul className="attention-list">
          {rows.map(({ message: m, minutesLeft }) => {
            const state = minutesLeft === null ? 'unknown' : minutesLeft <= 0 ? 'overdue' : 'pending';
            return (
              <li
                key={m.source_row}
                data-testid="attention-row"
                data-message-id={m.message_id}
                data-business-minutes-left={minutesLeft ?? undefined}
              >
                <div className="attention-main">
                  <div className="attention-content">
                    <bdi className="attention-subject">{m.subject || m.body || 'پیام بدون متن'}</bdi>
                    <div className="attention-meta">
                      {m.message_id && <code dir="ltr">{m.message_id}</code>}
                      {m.received_at && <time dateTime={m.received_at}>{formatDate(m.received_at, timezone)}</time>}
                    </div>
                  </div>
                  <span className={`sla-status ${state}`}>{describe(minutesLeft)}</span>
                </div>
                <DraftReply message={m} />
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
