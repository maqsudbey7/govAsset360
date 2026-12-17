import { AlertTriangle, Inbox, Loader2, X } from 'lucide-react';
import { useEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { ApiError } from '../api/client';
import { useI18n, type MessageKey, type Translate } from '../i18n';

export function errorText(error: unknown, t: Translate) {
  const code = error instanceof ApiError ? error.code : 'generic';
  const key = `errors.${code}` as MessageKey;
  const text = t(key);
  return text === key ? t('errors.generic') : text;
}

const variants = {
  primary: 'bg-navy-600 text-white shadow-sm shadow-navy-600/30 hover:bg-navy-700',
  secondary: 'border border-slate-200 bg-white text-slate-700 shadow-xs hover:border-navy-500/50 hover:bg-navy-50',
  danger: 'bg-red-700 text-white hover:bg-red-800',
  link: 'px-1! py-0! text-navy-600 hover:underline',
};

export function Button({ variant = 'primary', busy, className = '', children, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof variants; busy?: boolean }) {
  return (
    <button type="button" {...props} disabled={props.disabled || busy} className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-60 ${variants[variant]} ${className}`}>
      {busy && <Loader2 className="size-4 animate-spin" />}
      {children}
    </button>
  );
}

export function Field({ label, error, hint, children }: { label: string; error?: string; hint?: string; children: ReactNode }) {
  const { t } = useI18n();
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-slate-700">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
      {error && <span role="alert" className="mt-1 block text-xs text-red-700">{t(`errors.${error}` as MessageKey)}</span>}
    </label>
  );
}

export function Alert({ error, success }: { error?: unknown; success?: string }) {
  const { t } = useI18n();
  if (success) return <p role="status" className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{success}</p>;
  if (!error) return null;
  return <p role="alert" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{errorText(error, t)}</p>;
}

export function Loading() {
  const { t } = useI18n();
  return <div role="status" className="flex items-center justify-center gap-2 p-10 text-sm text-slate-500"><Loader2 className="size-5 animate-spin" />{t('common.loading')}</div>;
}

export function Empty({ text }: { text?: string }) {
  const { t } = useI18n();
  return <div className="flex flex-col items-center gap-2 p-10 text-sm text-slate-500"><Inbox className="size-7 text-slate-400" />{text ?? t('common.empty')}</div>;
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const { t } = useI18n();
  return (
    <div role="alert" className="flex flex-col items-center gap-3 p-10 text-sm text-slate-600">
      <AlertTriangle className="size-7 text-amber-600" />
      {errorText(error, t)}
      {retry && <Button variant="secondary" onClick={retry}>{t('common.retry')}</Button>}
    </div>
  );
}

export function Badge({ tone = 'slate', children }: { tone?: 'slate' | 'green' | 'navy' | 'amber' | 'red'; children: ReactNode }) {
  const tones = { red: 'bg-red-100 text-red-800', slate: 'bg-slate-100 text-slate-700', green: 'bg-emerald-100 text-emerald-800', navy: 'bg-navy-100 text-navy-800', amber: 'bg-amber-100 text-amber-900' };
  return <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${tones[tone]}`}>{children}</span>;
}

export function PageHeader({ title, action, about }: { title: string; action?: ReactNode; about?: string }) {
  return <div className="mb-5 flex flex-wrap items-center justify-between gap-3"><div><h1 className="text-2xl font-bold tracking-tight text-navy-900">{title}</h1>{about && <p className="mt-1 max-w-2xl text-sm text-slate-500">{about}</p>}</div>{action}</div>;
}

/** Native <dialog>: focus trapping and Escape handling come from the browser. */
export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const { t } = useI18n();
  useEffect(() => { ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} onClose={onClose} aria-label={title} className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-2xl p-0 shadow-2xl backdrop:bg-navy-900/50">
      <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
        <h2 className="font-semibold text-navy-900">{title}</h2>
        <button type="button" onClick={onClose} aria-label={t('common.close')} className="rounded p-1 text-slate-500 hover:bg-slate-100"><X className="size-4" /></button>
      </div>
      <div className="p-5">{children}</div>
    </dialog>
  );
}

export function FormActions({ onCancel, busy, submit }: { onCancel: () => void; busy: boolean; submit?: string }) {
  const { t } = useI18n();
  return (
    <div className="flex justify-end gap-2 pt-2">
      <Button variant="secondary" onClick={onCancel}>{t('common.cancel')}</Button>
      <Button type="submit" busy={busy}>{submit ?? t('common.save')}</Button>
    </div>
  );
}

export interface Column<T> { header: string; cell: (row: T) => ReactNode; className?: string }

export function DataTable<T extends { id: string }>({ columns, rows }: { columns: Column<T>[]; rows: T[] }) {
  if (!rows.length) return <Empty />;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-500 uppercase">
          <tr>{columns.map((c) => <th key={c.header} className={`px-4 py-2.5 font-medium ${c.className ?? ''}`}>{c.header}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row) => <tr key={row.id} className="hover:bg-navy-50/60">{columns.map((c) => <td key={c.header} className={`px-4 py-2.5 ${c.className ?? ''}`}>{c.cell(row)}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  );
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const { t } = useI18n();
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-4 py-3 text-sm text-slate-500">
      <span>{t('common.page', { page, pages, total })}</span>
      <span className="flex gap-2">
        <Button variant="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>{t('common.previous')}</Button>
        <Button variant="secondary" disabled={page >= pages} onClick={() => onPage(page + 1)}>{t('common.next')}</Button>
      </span>
    </div>
  );
}
