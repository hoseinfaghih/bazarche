import { useEffect, useMemo, useState } from 'react';
import { analyze } from './api';
import type { AnalyzeResult } from './types';
import UploadForm from './components/UploadForm';
import SummaryTiles from './components/SummaryTiles';
import CategoryBreakdown from './components/CategoryBreakdown';
import AttentionList from './components/AttentionList';
import MessagesTable from './components/MessagesTable';
import DataWarnings from './components/DataWarnings';
import { createAttentionClock, formatTehranInput, parseTehranInput } from './sla';

interface DashboardProps {
  result: AnalyzeResult;
  now: number;
  refreshLiveTime: ((now: number) => void) | null;
}

function Dashboard({ result, now, refreshLiveTime }: DashboardProps) {
  const attentionAt = useMemo(() => createAttentionClock(result.messages, result.sla), [result]);
  const { rows, urgentRows, unknownCount, nextRefreshMs } = attentionAt(now);

  useEffect(() => {
    if (!refreshLiveTime) return;
    const refresh = () => refreshLiveTime(Date.now());
    const timer = window.setTimeout(refresh, Math.max(1, nextRefreshMs - Date.now()));
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('focus', refresh);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [now, nextRefreshMs, refreshLiveTime]);

  return (
    <>
      <DataWarnings warnings={result.data_warnings} />
      <SummaryTiles total={result.total_unique_messages} urgent={urgentRows.size} />
      <div className="dashboard-grid">
        <AttentionList rows={rows} timezone={result.sla.timezone} unknownCount={unknownCount} />
        <CategoryBreakdown counts={result.category_counts} total={result.total_unique_messages} />
      </div>
      <MessagesTable messages={result.messages} urgentRows={urgentRows} timezone={result.sla.timezone} />
    </>
  );
}

export default function App() {
  const [result, setResult] = useState<AnalyzeResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [live, setLive] = useState(true);
  const [liveNow, setLiveNow] = useState(Date.now);
  const [historicalInput, setHistoricalInput] = useState('');
  const now = live ? liveNow : parseTehranInput(historicalInput);

  function changeMode(useLive: boolean) {
    if (useLive) setLiveNow(Date.now());
    else if (!historicalInput) setHistoricalInput(formatTehranInput(Date.now()));
    setLive(useLive);
  }

  async function handleSubmit(file: File) {
    const uploadReference = live ? Date.now() : now;
    if (uploadReference === null) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const analysis = await analyze(file, new Date(uploadReference).toISOString());
      setLiveNow(Date.now());
      setResult(analysis);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'تحلیل فایل با خطا روبه‌رو شد.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="container">
      <header className="dashboard-header">
        <h1>داشبورد پشتیبانی بازارچه</h1>
        <p>خروجی CSV پیام‌ها را بارگذاری کنید تا آمار و صف رسیدگی نمایش داده شوند.</p>
      </header>
      <UploadForm onSubmit={handleSubmit} loading={loading} canAnalyze={now !== null} />
      <div className="card reference-time">
        <label>
          حالت زمان مرجع
          <select value={live ? 'live' : 'historical'} onChange={(e) => changeMode(e.target.value === 'live')}>
            <option value="live">زنده</option>
            <option value="historical">تاریخی</option>
          </select>
        </label>
        {!live && (
          <label>
            تاریخ و ساعت مرجع (تهران، میلادی)
            <input
              type="datetime-local"
              dir="ltr"
              value={historicalInput}
              onChange={(e) => setHistoricalInput(e.target.value)}
              aria-invalid={now === null}
            />
          </label>
        )}
      </div>
      {now === null && <p className="notice" role="status">یک تاریخ و ساعت معتبر به وقت تهران وارد کنید.</p>}
      {loading && <p className="muted" role="status">در حال پردازش فایل پیام‌ها…</p>}
      {error && <p className="notice error" role="alert" dir="auto">{error}</p>}
      {result && now !== null && <Dashboard result={result} now={now} refreshLiveTime={live ? setLiveNow : null} />}
    </main>
  );
}
