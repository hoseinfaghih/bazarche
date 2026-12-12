export const CATEGORIES = [
  'delivery',
  'payment',
  'refund',
  'product_quality',
  'account',
  'other',
] as const;

export type Category = (typeof CATEGORIES)[number];

export interface Message {
  message_id: string;
  category: Category;
  is_urgent: boolean;
  order_ref: string | null;
  duplicate_of: string | null;
  customer_id: string;
  channel: string;
  received_at: string | null;
  answered_at: string | null;
  subject: string;
  body: string;
  severity: string | null;
  severity_hint: string | null;
  source_row: number;
  original_source_row: number;
  group_answered_at: string | null;
  attention_eligible: boolean | null;
  business_minutes_left: number | null;
  business_minutes_left_display: number | null;
}

export interface AnalyzeResult {
  total_unique_messages: number;
  category_counts: Partial<Record<Category, number>>;
  urgent_message_ids: string[];
  messages: Message[];
  attention_source_rows: number[];
  data_warnings: DataWarning[];
  sla: SlaSnapshot;
}

export interface DataWarning {
  source_row: number;
  code: string;
}

export interface SlaSnapshot {
  reference_time: string;
  timezone: string;
  working_weekdays: number[];
  shift_start: string;
  shift_end: string;
  holidays: string[];
  threshold_minutes: number;
}

export interface Draft {
  message_id: string;
  draft: string;
  language: 'fa' | 'en';
  blocked: boolean;
  warnings: string[];
}
