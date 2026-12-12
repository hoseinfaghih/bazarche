import type { Message, SlaSnapshot } from './types';

const DAY_MS = 86_400_000;
const MINUTE_MS = 60_000;
const NS_PER_MS = 1_000_000n;
const NS_PER_MINUTE = BigInt(MINUTE_MS) * NS_PER_MS;
const MIN_SUPPORTED_MS = Date.parse('1677-09-21T00:12:43.146Z');
const MAX_SUPPORTED_MS = Date.parse('2262-04-11T23:47:16.854Z');

function ceilDivide(value: bigint, divisor: bigint): bigint {
  return value > 0n ? (value + divisor - 1n) / divisor : value / divisor;
}

function millisecondsAtOrBefore(value: bigint): number {
  return -Number(ceilDivide(-value, NS_PER_MS));
}

function instant(timestamp: string | null): bigint | null {
  if (!timestamp) return null;
  const fraction = timestamp.match(/\.(\d{1,9})(?=Z$|[+-]\d{2}:\d{2}$)/);
  const digits = fraction?.[1].padEnd(9, '0') ?? '000000000';
  const millis = Date.parse(fraction ? timestamp.replace(fraction[0], `.${digits.slice(0, 3)}`) : timestamp);
  if (!Number.isFinite(millis)) return null;
  // Date carries milliseconds. Keep the remaining digits from the API separately.
  return BigInt(millis) * NS_PER_MS + BigInt(digits.slice(3));
}

function shiftOffset(clock: string): number {
  const [hours, minutes] = clock.split(':').map(Number);
  return (hours * 60 + minutes) * 60_000;
}

function wallTimeIn(timeZone: string) {
  const formatter = new Intl.DateTimeFormat('en-GB', {
    timeZone, calendar: 'gregory', numberingSystem: 'latn', hourCycle: 'h23',
    year: 'numeric', month: 'numeric', day: 'numeric',
    hour: 'numeric', minute: 'numeric', second: 'numeric',
  });
  return (ms: number) => {
    const parts: Record<string, number> = {};
    for (const { type, value } of formatter.formatToParts(ms)) {
      if (type !== 'literal') parts[type] = Number(value);
    }
    return Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second);
  };
}

const tehranWallTime = wallTimeIn('Asia/Tehran');

export function formatTehranInput(ms: number): string {
  return new Date(tehranWallTime(ms)).toISOString().slice(0, 16);
}

export function parseTehranInput(value: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return null;
  const wall = Date.parse(`${value}Z`);
  if (!Number.isFinite(wall) || new Date(wall).toISOString().slice(0, 16) !== value) return null;

  // Match the backend's rejection of times skipped or repeated during a Tehran offset change.
  const candidates = new Set([wall - DAY_MS, wall + DAY_MS].map(
    (sample) => wall - (tehranWallTime(sample) - sample),
  ));
  const matches = [...candidates].filter((ms) => tehranWallTime(ms) === wall);
  if (matches.length !== 1) return null;
  const [ms] = matches;
  // The backend represents the reference timestamp as signed 64-bit nanoseconds.
  return ms >= MIN_SUPPORTED_MS && ms <= MAX_SUPPORTED_MS ? ms : null;
}

function createBusinessCalendar(sla: SlaSnapshot, referenceMs: number) {
  const localWallTime = wallTimeIn(sla.timezone);
  const holidays = new Set(sla.holidays);
  const weekdays = new Set(sla.working_weekdays);
  const startOffset = shiftOffset(sla.shift_start);
  const endOffset = shiftOffset(sla.shift_end);

  function dayFor(ms: number): number {
    return Math.floor(localWallTime(ms) / DAY_MS);
  }

  function utcForWall(wallMs: number): bigint {
    // Measure the zone offset there, then correct the estimate at the actual instant.
    const estimated = wallMs - (localWallTime(wallMs) - wallMs);
    const offset = localWallTime(estimated) - estimated;
    return BigInt(wallMs - offset) * NS_PER_MS;
  }

  const shifts = new Map<number, { start: bigint; end: bigint } | null>();
  function shiftFor(day: number) {
    const cached = shifts.get(day);
    if (cached !== undefined) return cached;
    const wall = day * DAY_MS;
    const date = new Date(wall);
    const eligible = weekdays.has(date.getUTCDay() || 7) && !holidays.has(date.toISOString().slice(0, 10));
    const shift = eligible ? { start: utcForWall(wall + startOffset), end: utcForWall(wall + endOffset) } : null;
    shifts.set(day, shift);
    return shift;
  }

  function sizeOf(day: number): bigint {
    const shift = shiftFor(day);
    return shift ? shift.end - shift.start : 0n;
  }

  // A shared cumulative calendar means rows reuse completed days on every clock tick.
  let first = dayFor(referenceMs);
  let last = first;
  const elapsedAtStart = new Map([[first, 0n]]);

  function businessTime(at: bigint): bigint {
    const day = dayFor(millisecondsAtOrBefore(at));
    while (day < first) {
      elapsedAtStart.set(first - 1, elapsedAtStart.get(first)! - sizeOf(first - 1));
      first -= 1;
    }
    while (day > last) {
      elapsedAtStart.set(last + 1, elapsedAtStart.get(last)! + sizeOf(last));
      last += 1;
    }
    const elapsed = elapsedAtStart.get(day)!;
    const shift = shiftFor(day);
    if (!shift || at <= shift.start) return elapsed;
    return elapsed + (at < shift.end ? at : shift.end) - shift.start;
  }

  function activeShiftEnd(at: bigint): bigint | null {
    const shift = shiftFor(dayFor(millisecondsAtOrBefore(at)));
    return shift && at >= shift.start && at < shift.end ? shift.end : null;
  }

  return { businessTime, activeShiftEnd };
}

export interface AttentionRow {
  message: Message;
  minutesLeft: number | null;
}

export function createAttentionClock(messages: Message[], sla: SlaSnapshot) {
  const calendar = createBusinessCalendar(sla, Date.parse(sla.reference_time));
  const threshold = BigInt(sla.threshold_minutes) * NS_PER_MINUTE;
  const candidates = messages
    .filter((message) => message.source_row === message.original_source_row && message.severity === 'high')
    .map((message) => ({
      message,
      received: instant(message.received_at),
      answered: instant(message.group_answered_at),
    }));

  return (nowMs: number) => {
    const now = BigInt(nowMs) * NS_PER_MS;
    let businessNow: bigint | undefined;
    const shiftEnd = calendar.activeShiftEnd(now);
    const known: { message: Message; remaining: bigint }[] = [];
    const unknown: AttentionRow[] = [];
    let next = BigInt(Math.floor(nowMs / MINUTE_MS) + 1) * NS_PER_MINUTE;

    for (const { message, received, answered } of candidates) {
      if (answered !== null && answered <= now) continue;
      if (received !== null && received > now) {
        if (received < next) next = received;
        continue;
      }
      if (answered !== null && answered < next) next = answered;
      if (received === null) {
        unknown.push({ message, minutesLeft: null });
        continue;
      }
      businessNow ??= calendar.businessTime(now);
      const remaining = threshold - (businessNow - calendar.businessTime(received));
      known.push({ message, remaining });
      if (remaining > 0n && shiftEnd !== null && now + remaining <= shiftEnd && now + remaining < next) {
        next = now + remaining;
      }
    }

    known.sort((a, b) => a.remaining === b.remaining
      ? a.message.source_row - b.message.source_row : a.remaining < b.remaining ? -1 : 1);
    const rows: AttentionRow[] = known.map(({ message, remaining }) => ({
      message,
      minutesLeft: Number(ceilDivide(remaining, NS_PER_MINUTE)),
    }));
    const urgentRows = new Set(known.filter((row) => row.remaining <= 0n).map((row) => row.message.source_row));
    return {
      rows: [...rows, ...unknown],
      urgentRows,
      unknownCount: unknown.length,
      nextRefreshMs: Number(ceilDivide(next, NS_PER_MS)),
    };
  };
}
