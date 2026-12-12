import { useState, type FormEvent } from 'react';

interface Props {
  onSubmit: (file: File) => void;
  loading: boolean;
  canAnalyze: boolean;
}

export default function UploadForm({ onSubmit, loading, canAnalyze }: Props) {
  const [file, setFile] = useState<File | null>(null);

  function submit(e: FormEvent) {
    e.preventDefault();
    if (file && !loading && canAnalyze) onSubmit(file);
  }

  return (
    <form className="card upload" onSubmit={submit} aria-busy={loading}>
      <label className="file-picker">
        <span className="file-action">انتخاب فایل CSV</span>
        <input
          className="visually-hidden"
          data-testid="upload-input"
          type="file"
          accept=".csv,text/csv"
          disabled={loading}
          aria-label="انتخاب فایل CSV"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        <bdi className="file-name">{file?.name ?? 'فایلی انتخاب نشده است'}</bdi>
      </label>
      <button type="submit" data-testid="analyze-button" disabled={!file || loading || !canAnalyze}>
        {loading ? 'در حال تحلیل…' : 'تحلیل پیام‌ها'}
      </button>
    </form>
  );
}
