import { createAttentionClock, formatTehranInput, parseTehranInput } from './sla';
import type { Message, SlaSnapshot } from './types';

const sla: SlaSnapshot = {
  reference_time: '2026-10-26T07:30:00Z',
  timezone: 'Asia/Tehran',
  working_weekdays: [1, 2, 3, 6, 7],
  shift_start: '09:00',
  shift_end: '17:00',
  holidays: ['2026-04-01'],
  threshold_minutes: 120,
};

function message(row: number, data: Partial<Message> = {}): Message {
  return {
    message_id: `M${row}`, customer_id: 'C1', category: 'account', is_urgent: false,
    channel: 'email', order_ref: null, duplicate_of: null, answered_at: null,
    received_at: '2026-10-26T05:30:00Z', subject: '', body: 'Someone accessed my account.',
    severity: 'high', severity_hint: null, source_row: row, original_source_row: row,
    group_answered_at: null, attention_eligible: false,
    business_minutes_left: null, business_minutes_left_display: null,
    ...data,
  };
}

describe('attention clock', () => {
  it('orders by exact lateness and uses the same boundary for rows and the total', () => {
    const clock = createAttentionClock([
      message(2, { received_at: '2026-10-26T05:50:00Z' }),
      message(3, { received_at: '2026-10-25T13:00:00Z' }),
      message(4),
    ], sla);
    const cutoff = Date.parse(sla.reference_time);
    const before = clock(cutoff - 1);
    expect(before.rows.map((r) => [r.message.source_row, r.minutesLeft])).toEqual([[3, -29], [4, 1], [2, 21]]);
    expect([...before.urgentRows]).toEqual([3]);
    expect(before.nextRefreshMs).toBe(cutoff);
    const at = clock(cutoff);
    expect(at.rows.map((r) => r.minutesLeft)).toEqual([-30, 0, 20]);
    expect([...at.urgentRows]).toEqual([3, 4]);
  });

  it('preserves fractional timestamp ordering at the millisecond clock boundary', () => {
    const cutoff = Date.parse(sla.reference_time);
    const clock = createAttentionClock([
      message(2, { received_at: '2026-10-26T05:30:00.000000002Z' }),
      message(3, { received_at: '2026-10-26T05:30:00.000000001Z' }),
    ], sla);
    const before = clock(cutoff);
    expect(before.rows.map((r) => [r.message.source_row, r.minutesLeft])).toEqual([[3, 1], [2, 1]]);
    expect(before.urgentRows.size).toBe(0);
    expect(before.nextRefreshMs).toBe(cutoff + 1);
    expect(clock(cutoff + 1).urgentRows.size).toBe(2);
  });

  it('waits across a holiday and the Thursday–Friday weekend', () => {
    const clock = createAttentionClock([message(2, { received_at: '2026-03-31T12:30:00Z' })], sla);
    for (const time of ['2026-03-31T13:30:00Z', '2026-04-01T08:30:00Z', '2026-04-03T13:00:00Z', '2026-04-04T05:30:00Z']) {
      expect(clock(Date.parse(time)).rows[0].minutesLeft).toBe(60);
    }
    expect(clock(Date.parse('2026-04-04T06:30:00Z')).rows[0].minutesLeft).toBe(0);
  });

  it('refreshes at shift opening before a deadline one second into the shift', () => {
    const clock = createAttentionClock([message(2, { received_at: '2026-10-25T11:30:01Z' })], sla);
    const opens = Date.parse('2026-10-26T05:30:00Z');
    expect(clock(opens - 30_000).nextRefreshMs).toBe(opens);
    expect(clock(opens).nextRefreshMs).toBe(opens + 1000);
    expect(clock(opens + 1000).rows[0].minutesLeft).toBe(0);
  });

  it('uses the historical Tehran offset instead of a fixed UTC offset', () => {
    const clock = createAttentionClock(
      [message(2, { received_at: '2021-07-05T04:30:00Z' })],
      { ...sla, reference_time: '2021-07-05T06:30:00Z' },
    );
    expect(clock(Date.parse('2021-07-05T06:30:00Z')).rows[0].minutesLeft).toBe(0);
  });

  it('updates future receipt and group reply eligibility without counting unknown times or resends', () => {
    const when = '2026-10-26T07:31:00Z';
    const clock = createAttentionClock([
      message(2, { group_answered_at: when }),
      message(3, { original_source_row: 2, duplicate_of: 'M2' }),
      message(4, { received_at: null }),
      message(5, { received_at: when }),
      message(6, { severity: 'medium' }),
      message(7, { group_answered_at: '2026-10-26T07:20:00Z' }),
    ], sla);
    const before = clock(Date.parse(when) - 1000);
    expect(before.rows.map((r) => [r.message.source_row, r.minutesLeft])).toEqual([[2, 0], [4, null]]);
    expect([...before.urgentRows]).toEqual([2]);
    expect(before.unknownCount).toBe(1);
    expect(before.nextRefreshMs).toBe(Date.parse(when));
    const after = clock(Date.parse(when));
    expect(after.rows.map((r) => [r.message.source_row, r.minutesLeft])).toEqual([[5, 120], [4, null]]);
    expect(after.urgentRows.size).toBe(0);
  });
});

describe('manual Tehran time', () => {
  it('round-trips an ordinary time and accounts for the historical summer offset', () => {
    expect(parseTehranInput('2026-10-26T11:00')).toBe(Date.parse('2026-10-26T07:30:00Z'));
    expect(formatTehranInput(Date.parse('2026-10-26T07:30:59Z'))).toBe('2026-10-26T11:00');
    expect(parseTehranInput('2021-07-05T09:00')).toBe(Date.parse('2021-07-05T04:30:00Z'));
  });

  it.each(['', '2026-02-31T12:00', '2021-03-22T00:30', '2021-09-21T23:30'])(
    'rejects invalid or ambiguous local time %s',
    (value) => expect(parseTehranInput(value)).toBeNull(),
  );
});
