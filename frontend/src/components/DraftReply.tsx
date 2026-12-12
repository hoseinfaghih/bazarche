import { useRef, useState } from 'react';
import { requestDraft } from '../api';
import type { Draft, Message } from '../types';

const warningText = new Map([
  ['empty_message', 'متنی برای تهیهٔ پیش‌نویس وجود ندارد.'],
  ['invalid_message', 'متن پیام قابل خواندن نیست.'],
  ['message_too_long', 'متن پیام برای تهیهٔ پیش‌نویس بیش از حد طولانی است.'],
  ['llm_unavailable', 'سرویس تولید پیش‌نویس در دسترس نیست.'],
  ['llm_timeout', 'مهلت دریافت پیش‌نویس تمام شد.'],
  ['invalid_model_output', 'پاسخ مدل معتبر نبود.'],
  ['unsafe_draft', 'پیش‌نویس از بررسی ایمنی عبور نکرد.'],
  ['no_safe_draft', 'برای این پیام پیش‌نویس امنی پیدا نشد.'],
]);

export default function DraftReply({ message }: { message: Message }) {
  const [draft, setDraft] = useState<Draft | null>(null);
  const [pending, setPending] = useState(false);
  const [warning, setWarning] = useState('');
  const [copying, setCopying] = useState(false);
  const [copiedText, setCopiedText] = useState<string | null>(null);
  const inFlight = useRef(false);

  async function generate() {
    if (inFlight.current || draft) return;
    inFlight.current = true;
    setPending(true);
    setWarning('');
    try {
      const { message_id, customer_id, subject, body } = message;
      const reply = await requestDraft({ message_id, customer_id, subject, body });
      if (reply.blocked || !reply.draft.trim() || reply.warnings.length) {
        const warnings = reply.warnings.map((code) => warningText.get(code)).filter(Boolean);
        setWarning(warnings.join(' ') || 'پیش‌نویس قابل نمایش نیست.');
      } else {
        setDraft(reply);
      }
    } catch {
      setWarning('دریافت پیش‌نویس انجام نشد. دوباره تلاش کنید.');
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }

  async function approve() {
    if (!draft?.draft.trim() || copying) return;
    const text = draft.draft;
    setCopying(true);
    setWarning('');
    setCopiedText(null);
    try {
      await navigator.clipboard.writeText(text);
      setCopiedText(text);
    } catch {
      setWarning('کپی در کلیپ‌بورد انجام نشد. می‌توانید متن را دستی کپی کنید.');
    } finally {
      setCopying(false);
    }
  }

  return (
    <div className="draft-reply" aria-busy={pending}>
      <button
        type="button"
        className="button-secondary"
        data-testid="draft-button"
        disabled={pending || draft !== null}
        onClick={generate}
      >
        {pending ? 'در حال تهیه…' : draft ? 'پیش‌نویس آماده است' : 'پیش‌نویس پاسخ'}
      </button>
      {draft && (
        <div className="draft-editor">
          <label>
            متن پیش‌نویس
            <textarea
              data-testid="draft-text"
              lang={draft.language}
              dir={draft.language === 'fa' ? 'rtl' : 'ltr'}
              rows={4}
              value={draft.draft}
              onChange={(e) => {
                setDraft({ ...draft, draft: e.target.value });
                setCopiedText(null);
              }}
            />
          </label>
          <button type="button" data-testid="draft-approve" disabled={!draft.draft.trim() || copying} onClick={approve}>
            {copying ? 'در حال کپی…' : 'تأیید و کپی'}
          </button>
          {copiedText === draft.draft && <span role="status">متن در کلیپ‌بورد کپی شد.</span>}
        </div>
      )}
      {warning && <p className="notice draft-warning" role="alert" data-testid="draft-warning">{warning}</p>}
    </div>
  );
}
