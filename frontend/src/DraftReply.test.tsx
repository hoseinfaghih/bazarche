import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import AttentionList from './components/AttentionList';
import type { Draft, Message } from './types';

const message: Message = {
  message_id: 'M1', customer_id: 'C1', category: 'payment', is_urgent: true,
  order_ref: null, duplicate_of: null, channel: 'email',
  received_at: '2026-10-26T05:30:00Z', answered_at: null,
  subject: 'Duplicate charge', body: 'I was charged twice.',
  severity: 'high', severity_hint: null, source_row: 2, original_source_row: 2,
  group_answered_at: null, attention_eligible: true,
  business_minutes_left: 0, business_minutes_left_display: 0,
};
const safeDraft: Draft = {
  message_id: 'M1', draft: 'Hello, thanks for reporting the duplicate charge.',
  language: 'en', blocked: false, warnings: [],
};
const clipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, 'clipboard');

function clipboard(writeText = vi.fn().mockResolvedValue(undefined)) {
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
  return writeText;
}

function renderList() {
  render(<AttentionList rows={[{ message, minutesLeft: 0 }]} timezone="Asia/Tehran" unknownCount={0} />);
  return within(screen.getByTestId('attention-row'));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  if (clipboardDescriptor) Object.defineProperty(navigator, 'clipboard', clipboardDescriptor);
  else Reflect.deleteProperty(navigator, 'clipboard');
});

it('requests only on click, prevents double generation and copies just the edited text', async () => {
  let respond!: (result: Response) => void;
  const fetch = vi.fn().mockReturnValue(new Promise<Response>((resolve) => { respond = resolve; }));
  vi.stubGlobal('fetch', fetch);
  const writeText = clipboard();
  const row = renderList();
  const button = row.getByTestId('draft-button');
  expect(fetch).not.toHaveBeenCalled();
  expect(row.queryByTestId('draft-text')).not.toBeInTheDocument();

  fireEvent.click(button);
  fireEvent.click(button);
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(button).toBeDisabled();
  expect(button).toHaveTextContent('در حال تهیه');
  expect(fetch.mock.calls[0][0]).toBe('/api/draft');
  expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({
    message_id: 'M1', customer_id: 'C1', subject: message.subject, body: message.body,
  });
  await act(async () => respond(Response.json(safeDraft)));
  const text = row.getByTestId('draft-text');
  expect(text.tagName).toBe('TEXTAREA');
  expect(text).toHaveValue(safeDraft.draft);
  expect(text).toHaveAttribute('dir', 'ltr');
  expect(writeText).not.toHaveBeenCalled();

  const edited = 'Hello, my edited reply.\nPlease share the order reference.';
  fireEvent.change(text, { target: { value: edited } });
  fireEvent.click(row.getByTestId('draft-approve'));
  await waitFor(() => expect(writeText).toHaveBeenCalledTimes(1));
  expect(writeText).toHaveBeenCalledWith(edited);
  expect(await row.findByRole('status')).toHaveTextContent('متن در کلیپ‌بورد کپی شد.');
  expect(fetch).toHaveBeenCalledTimes(1);
});

it('shows a warning and discards any text on a blocked response', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({
    ...safeDraft, blocked: true, warnings: ['unsafe_draft'],
  })));
  const row = renderList();
  fireEvent.click(row.getByTestId('draft-button'));
  expect(await row.findByTestId('draft-warning')).toHaveTextContent('پیش‌نویس از بررسی ایمنی عبور نکرد.');
  expect(row.queryByTestId('draft-text')).not.toBeInTheDocument();
  expect(row.queryByTestId('draft-approve')).not.toBeInTheDocument();
  expect(row.getByTestId('draft-button')).toBeEnabled();
});

it('allows a retry after failure and keeps the edited Persian text on clipboard failure', async () => {
  const fetch = vi.fn()
    .mockRejectedValueOnce(new TypeError('network error'))
    .mockResolvedValueOnce(Response.json({ ...safeDraft, language: 'fa', draft: 'سلام، موضوع را توضیح دهید.' }));
  vi.stubGlobal('fetch', fetch);
  const writeText = clipboard(vi.fn().mockRejectedValue(new Error('permission denied')));
  const row = renderList();
  fireEvent.click(row.getByTestId('draft-button'));
  expect(await row.findByTestId('draft-warning')).toHaveTextContent('دریافت پیش‌نویس انجام نشد');

  fireEvent.click(row.getByTestId('draft-button'));
  const text = await row.findByTestId('draft-text');
  expect(text).toHaveAttribute('dir', 'rtl');
  expect(row.queryByTestId('draft-warning')).not.toBeInTheDocument();
  fireEvent.change(text, { target: { value: ' ' } });
  expect(row.getByTestId('draft-approve')).toBeDisabled();
  fireEvent.change(text, { target: { value: 'سلام، لطفاً شناسهٔ سفارش را بنویسید.' } });
  fireEvent.click(row.getByTestId('draft-approve'));
  expect(await row.findByTestId('draft-warning')).toHaveTextContent('کپی در کلیپ‌بورد انجام نشد');
  expect(writeText).toHaveBeenCalledTimes(1);
  expect(text).toHaveValue('سلام، لطفاً شناسهٔ سفارش را بنویسید.');
  expect(fetch).toHaveBeenCalledTimes(2);
});
