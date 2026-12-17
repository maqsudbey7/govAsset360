import { Plus } from 'lucide-react';
import { useDeferredValue, useState, type ReactNode } from 'react';
import { api } from '../api/client';
import { AutoForm, nullable, type FieldSpec } from '../components/AutoForm';
import type { RemoteSource } from '../components/SearchSelect';
import { Button, DataTable, ErrorState, Loading, Modal, Pagination, type Column } from '../components/ui';
import { useI18n, type MessageKey } from '../i18n';
import type { Page } from '../types';
import { useOrgMutation, useOrgQuery } from './useOrgData';

export type Source = 'assets' | 'employees' | 'vehicles' | 'contracts' | 'buildings' | 'categories' | 'warehouses' | 'stock-items';

export interface Spec {
  name: string;
  label: MessageKey;
  type?: FieldSpec['type'];
  required?: boolean;
  wide?: boolean;
  source?: Source; // options from another resource
  codes?: { prefix: string; values: string[] }; // fixed, translated options
  hidden?: boolean; // form only, not a table column
  initial?: string;
}

type Row = Record<string, unknown> & { id: string };

const optionLabel: Record<Source, (row: Row) => string> = {
  assets: (r) => `${r.inventory_number} · ${r.name}`,
  employees: (r) => String(r.name),
  vehicles: (r) => String(r.plate),
  contracts: (r) => String(r.number),
  buildings: (r) => String(r.name),
  categories: (r) => String(r.name),
  warehouses: (r) => String(r.name),
  'stock-items': (r) => `${r.code} · ${r.name}`,
};

export function useSource(source: Source, enabled: boolean) {
  const page_size = source === 'assets' ? 200 : 500;
  const data = useOrgQuery<Page<Row>>(`/${source}`, { page_size }, enabled).data;
  return (data?.items ?? []).map((r) => ({ value: r.id, label: optionLabel[source](r) }));
}

// Unbounded collections are searched on the server instead of preloaded.
const REMOTE: Source[] = ['assets', 'employees'];
const SOURCES: Source[] = ['assets', 'employees', 'vehicles', 'contracts', 'buildings', 'categories', 'warehouses', 'stock-items'];

/** List, create and edit for one simple resource, described by `specs`. */
export function ResourceTable({ path, specs, manage, createLabel, rowActions, editable = () => true }: {
  path: string;
  specs: Spec[];
  manage: boolean;
  createLabel: MessageKey;
  rowActions?: (row: Row) => ReactNode;
  editable?: (row: Row) => boolean;
}) {
  const { t } = useI18n();
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Row | 'new' | null>(null);
  const q = useDeferredValue(search);
  const list = useOrgQuery<Page<Row>>(path, { q, page });
  const needed = new Set(specs.map((s) => s.source));
  // The list of sources is constant, so hooks run in the same order every render.
  const options = Object.fromEntries(SOURCES.map((s) => [s, useSource(s, !REMOTE.includes(s) && needed.has(s))])) as Record<Source, { value: string; label: string }[]>;
  const referenced = specs.filter((s) => s.source && REMOTE.includes(s.source)).flatMap((s) => (list.data?.items ?? []).map((r) => String(r[s.name] ?? ''))).filter(Boolean);
  const names = useOrgQuery<Record<string, string>>('/names', { ids: [...new Set(referenced)].join(',') }, referenced.length > 0).data;
  const row = editing === 'new' ? null : editing;
  const save = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}${path}${row ? `/${row.id}` : ''}`, row ? 'PATCH' : 'POST', v), () => setEditing(null));

  const choices = (s: Spec) => s.source ? options[s.source] : s.codes?.values.map((v) => ({ value: v, label: t(`${s.codes!.prefix}.${v}` as MessageKey) }));
  const show = (s: Spec, value: unknown) => {
    if (value === null || value === undefined || value === '') return '—';
    if (s.source && REMOTE.includes(s.source)) return names?.[String(value)] ?? '…';
    const found = choices(s)?.find((o) => o.value === value);
    if (s.type === 'number') return Number(value).toLocaleString('ru-RU');
    return found?.label ?? String(value);
  };
  const columns: Column<Row>[] = specs.filter((s) => !s.hidden).map((s, index) => ({
    header: t(s.label),
    cell: (r) => <span className={index === 0 ? 'font-medium' : ''}>{show(s, r[s.name])}</span>,
  }));
  if (manage || rowActions) columns.push({
    header: t('common.actions'), className: 'text-right whitespace-nowrap', cell: (r) => <span className="inline-flex gap-3">
      {rowActions?.(r)}
      {manage && editable(r) && <Button variant="link" onClick={() => { save.reset(); setEditing(r); }}>{t('common.edit')}</Button>}
    </span>,
  });
  const fields: FieldSpec[] = specs.map((s) => ({ name: s.name, label: t(s.label), type: s.source && REMOTE.includes(s.source) ? 'remote' : s.source || s.codes ? 'select' : s.type, source: s.source as RemoteSource | undefined, required: s.required, wide: s.wide, options: choices(s) }));

  return (
    <div className="card">
      <div className="flex flex-wrap justify-between gap-2 border-b border-slate-100 p-3">
        <input className="input max-w-xs" placeholder={t('common.search')} aria-label={t('common.search')} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        {manage && <Button onClick={() => { save.reset(); setEditing('new'); }}><Plus className="size-4" />{t(createLabel)}</Button>}
      </div>
      {list.error ? <ErrorState error={list.error} retry={() => void list.refetch()} /> : !list.data ? <Loading /> : <>
        <DataTable columns={columns} rows={list.data.items} />
        <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
      </>}
      {editing && (
        <Modal title={row ? t('common.edit') : t(createLabel)} onClose={() => setEditing(null)}>
          <AutoForm fields={fields} initial={Object.fromEntries(specs.map((s) => [s.name, String(row?.[s.name] ?? s.initial ?? '')]))}
            busy={save.isPending} error={save.error} onCancel={() => setEditing(null)}
            onSubmit={(v) => {
              const body = nullable(v);
              // Omitted on create so that server defaults apply.
              if (!row) for (const key of Object.keys(body)) if (body[key] === null) delete body[key];
              save.mutate(body);
            }} />
        </Modal>
      )}
    </div>
  );
}
