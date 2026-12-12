import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import App from './App';
import type { AnalyzeResult, Message } from './types';

const cutoff = Date.parse('2026-10-26T07:30:00Z');
const row: Message = {
  message_id: 'M1', customer_id: 'C1', category: 'account', is_urgent: false,
  channel: 'email', order_ref: null, duplicate_of: null, answered_at: null,
  received_at: '2026-10-26T05:30:00Z', subject: 'Unknown device', body: 'Someone accessed my account.',
  severity: 'high', severity_hint: null, source_row: 2, original_source_row: 2,
  group_answered_at: null, attention_eligible: true,
  business_minutes_left: 1 / 60_000, business_minutes_left_display: 1,
};
const result: AnalyzeResult = {
  total_unique_messages: 2, category_counts: { account: 2 }, urgent_message_ids: [],
  messages: [row, { ...row, message_id: 'M2', source_row: 3, original_source_row: 3,
    received_at: null, attention_eligible: null, business_minutes_left: null, business_minutes_left_display: null }],
  attention_source_rows: [2],
  data_warnings: [{ source_row: 3, code: 'invalid_received_at' }],
  sla: {
    reference_time: '2026-10-26T07:29:59.999Z', timezone: 'Asia/Tehran', working_weekdays: [1, 2, 3, 6, 7],
    shift_start: '09:00', shift_end: '17:00', holidays: [], threshold_minutes: 120,
  },
};

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

async function upload(file: File) {
  fireEvent.change(screen.getByTestId('upload-input'), { target: { files: [file] } });
  await act(async () => fireEvent.click(screen.getByTestId('analyze-button')));
}

it('uses the browser clock, live queue and one upload while reporting unknown times', async () => {
  vi.useFakeTimers();
  vi.setSystemTime(cutoff - 1);
  const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => result });
  vi.stubGlobal('fetch', fetch);
  render(<App />);
  expect(screen.getByRole('combobox', { name: 'حالت زمان مرجع' })).toHaveValue('live');
  const file = new File(['csv'], 'support.csv', { type: 'text/csv' });

  await upload(file);
  const call = fetch.mock.calls[0];
  expect(new URL(call[0], window.location.href).searchParams.get('now')).toBe(result.sla.reference_time);
  expect(call[1].body.get('file')).toBe(file);
  const [known, unknown] = screen.getAllByTestId('attention-row');
  expect(known).toHaveAttribute('data-business-minutes-left', '1');
  expect(unknown).not.toHaveAttribute('data-business-minutes-left');
  expect(screen.getByTestId('urgent')).toHaveTextContent('۰');

  act(() => vi.advanceTimersByTime(1));
  expect(known).toHaveAttribute('data-business-minutes-left', '0');
  expect(screen.getByTestId('urgent')).toHaveTextContent('۱');
  expect(fetch).toHaveBeenCalledTimes(1);
});

it('freezes historical SLA and restores the current live time from the same result', async () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date('2026-10-26T07:31:30Z'));
  const historicalResult = {
    ...result,
    messages: [
      { ...row, group_answered_at: '2026-10-26T07:31:00Z' },
      { ...row, message_id: 'M3', source_row: 3, original_source_row: 3, received_at: '2026-10-26T07:20:00Z' },
    ],
  };
  const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => historicalResult });
  vi.stubGlobal('fetch', fetch);
  render(<App />);
  await upload(new File(['csv'], 'support.csv', { type: 'text/csv' }));
  const mode = screen.getByRole('combobox', { name: 'حالت زمان مرجع' });
  const queue = () => screen.getAllByTestId('attention-row').map((item) => [
    item.getAttribute('data-message-id'), item.getAttribute('data-business-minutes-left'),
  ]);
  expect(queue()).toEqual([['M3', '109']]);

  fireEvent.change(mode, { target: { value: 'historical' } });
  const input = screen.getByLabelText('تاریخ و ساعت مرجع (تهران، میلادی)');
  expect(input).toHaveValue('2026-10-26T11:01');
  fireEvent.change(input, { target: { value: '2026-10-26T10:30' } });
  expect(queue()).toEqual([['M1', '30']]);
  fireEvent.change(input, { target: { value: '2026-10-26T11:00' } });
  expect(queue()).toEqual([['M1', '0'], ['M3', '110']]);
  expect(screen.getByTestId('urgent')).toHaveTextContent('۱');
  act(() => {
    vi.advanceTimersByTime(5 * 60_000);
    window.dispatchEvent(new Event('focus'));
  });
  expect(queue()).toEqual([['M1', '0'], ['M3', '110']]);
  expect(screen.getByTestId('urgent')).toHaveTextContent('۱');

  fireEvent.change(mode, { target: { value: 'live' } });
  expect(queue()).toEqual([['M3', '104']]);
  expect(screen.getByTestId('urgent')).toHaveTextContent('۰');
  act(() => vi.advanceTimersByTime(30_000));
  expect(queue()).toEqual([['M3', '103']]);
  fireEvent.change(mode, { target: { value: 'historical' } });
  expect(screen.getByLabelText('تاریخ و ساعت مرجع (تهران، میلادی)')).toHaveValue('2026-10-26T11:00');
  expect(queue()).toEqual([['M1', '0'], ['M3', '110']]);
  expect(fetch).toHaveBeenCalledTimes(1);
});

it('sends the selected Tehran time as UTC on a first historical upload', async () => {
  vi.useFakeTimers();
  vi.setSystemTime(cutoff - 1);
  const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => result });
  vi.stubGlobal('fetch', fetch);
  render(<App />);
  fireEvent.change(screen.getByRole('combobox', { name: 'حالت زمان مرجع' }), {
    target: { value: 'historical' },
  });
  const input = screen.getByLabelText('تاریخ و ساعت مرجع (تهران، میلادی)');
  const file = new File(['csv'], 'support.csv', { type: 'text/csv' });
  fireEvent.change(input, { target: { value: '' } });
  await upload(file);
  expect(fetch).not.toHaveBeenCalled();
  fireEvent.change(input, { target: { value: '2026-10-26T10:30' } });
  await upload(file);

  expect(fetch).toHaveBeenCalledTimes(1);
  expect(new URL(fetch.mock.calls[0][0], window.location.href).searchParams.get('now'))
    .toBe('2026-10-26T07:00:00.000Z');
  expect(screen.getAllByTestId('attention-row')[0]).toHaveAttribute('data-business-minutes-left', '30');
});
