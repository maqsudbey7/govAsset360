import { Download, Plus, Upload } from 'lucide-react';
import { useDeferredValue, useState } from 'react';
import { Link } from 'react-router';
import { api, download, query } from '../api/client';
import { Alert, Badge, Button, DataTable, ErrorState, Loading, Modal, PageHeader, Pagination, type Column } from '../components/ui';
import { Labels } from '../features/AssetExtras';
import { AssetForm, CONDITIONS, STATUSES, toOptions } from '../features/assetForms';
import { useOptions, useOrgMutation, useOrgQuery, useOrgUrl } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n } from '../i18n';
import type { Asset, Building, Category, Department, ImportResult, Page } from '../types';

export const statusTone = (status: string) =>
  status === 'IN_USE' || status === 'ACTIVE' ? 'green' : status === 'MISSING' || status === 'DAMAGED' || status === 'TRANSFER_PENDING' || status === 'UNDER_MAINTENANCE' ? 'amber' : 'slate';

function ImportDialog({ close }: { close: () => void }) {
  const { t } = useI18n();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const run = useOrgMutation<boolean>(async (dryRun, base) => {
    const form = new FormData();
    form.append('file', file!);
    setResult(await api<ImportResult>(`${base}/assets/import?dry_run=${dryRun}`, 'POST', form));
  }, () => {});
  const clean = result && !result.errors.length;
  return (
    <Modal title={t('asset.import')} onClose={close}>
      <div className="space-y-4">
        <p className="text-xs text-slate-500">{t('asset.importHint')}</p>
        <input type="file" accept=".csv,.xlsx" className="input" aria-label={t('asset.import')} onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); run.reset(); }} />
        <Alert error={run.error} success={clean ? (result.dry_run ? t('asset.checked', { rows: result.rows }) : t('asset.imported', { count: result.created })) : undefined} />
        {result && result.errors.length > 0 && (
          <ul className="max-h-48 overflow-y-auto rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            {result.errors.map((e, i) => <li key={i}>{t('asset.rowError', { row: e.row, field: e.field })}: {t(`errors.${e.code}` as 'errors.generic')}</li>)}
          </ul>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={close}>{t('common.close')}</Button>
          <Button variant="secondary" disabled={!file} busy={run.isPending} onClick={() => run.mutate(true)}>{t('asset.check')}</Button>
          <Button disabled={!(clean && result.dry_run)} busy={run.isPending} onClick={() => run.mutate(false)}>{t('asset.doImport')}</Button>
        </div>
      </div>
    </Modal>
  );
}

export function AssetsPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const base = useOrgUrl();
  const [filters, setFilters] = useState({ q: '', category_id: '', department_id: '', building_id: '', status: '', condition: '', archived: false });
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<'new' | 'import' | null>(null);
  const [labels, setLabels] = useState(false);
  const [exportError, setExportError] = useState<unknown>(null);
  const q = useDeferredValue(filters.q);
  const params = { ...filters, q, archived: filters.archived || undefined };
  const list = useOrgQuery<Page<Asset>>('/assets', { ...params, page });
  const categories = useOptions<Category>('/categories', true);
  const departments = useOptions<Department>('/departments', true);
  const buildings = useOptions<Building>('/buildings', can('locations.read'));

  const set = (patch: Partial<typeof filters>) => { setFilters({ ...filters, ...patch }); setPage(1); };
  const exportAs = (format: 'csv' | 'xlsx') => {
    setExportError(null);
    download(query(`${base}/assets/export`, { ...params, format }), `assets.${format}`).catch(setExportError);
  };

  const select = (key: 'category_id' | 'department_id' | 'building_id' | 'status' | 'condition', label: string, options: { value: string; label: string }[]) => (
    <select className="input w-auto! max-w-52" aria-label={label} value={filters[key]} onChange={(e) => set({ [key]: e.target.value })}>
      <option value="">{label}: {t('common.all')}</option>
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );

  const columns: Column<Asset>[] = [
    { header: t('asset.inventoryNumber'), cell: (a) => <code className="text-xs whitespace-nowrap">{a.inventory_number}</code> },
    { header: t('common.name'), cell: (a) => <><Link className="font-medium text-navy-700 hover:underline" to={`/assets/${a.id}`}>{a.name}</Link><span className="block text-xs text-slate-500">{a.category_name}</span></> },
    { header: t('asset.department'), cell: (a) => a.department_name ?? '—' },
    { header: t('asset.room'), cell: (a) => a.room_name ? <>{a.room_name}<span className="block text-xs text-slate-500">{a.building_name}</span></> : '—' },
    { header: t('asset.employee'), cell: (a) => a.employee_name ?? '—' },
    { header: t('asset.condition'), cell: (a) => t(`condition.${a.condition}` as 'condition.GOOD') },
    { header: t('common.status'), cell: (a) => <Badge tone={statusTone(a.status)}>{t(`status.${a.status}` as 'status.ACTIVE')}</Badge> },
  ];

  return (
    <>
      <PageHeader about={t('about.assets')} title={t('asset.list')} action={<span className="flex flex-wrap gap-2">
        {can('assets.export') && (['csv', 'xlsx'] as const).map((f) => <Button key={f} variant="secondary" onClick={() => exportAs(f)}><Download className="size-4" />{t('asset.export')} {f.toUpperCase()}</Button>)}
        {!!list.data?.items.length && <Button variant="secondary" onClick={() => setLabels(true)}>{t('ux.printLabels')}</Button>}
        {can('assets.manage') && <>
          <Button variant="secondary" onClick={() => setDialog('import')}><Upload className="size-4" />{t('asset.import')}</Button>
          <Button onClick={() => setDialog('new')}><Plus className="size-4" />{t('asset.new')}</Button>
        </>}
      </span>} />
      <div className="mb-3"><Alert error={exportError} /></div>
      <div className="card">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 p-3">
          <input className="input max-w-xs" placeholder={t('common.search')} aria-label={t('common.search')} value={filters.q} onChange={(e) => set({ q: e.target.value })} />
          {select('category_id', t('asset.category'), toOptions(categories))}
          {select('department_id', t('asset.department'), toOptions(departments))}
          {can('locations.read') && select('building_id', t('asset.building'), toOptions(buildings))}
          {select('status', t('common.status'), STATUSES.map((s) => ({ value: s, label: t(`status.${s}`) })))}
          {select('condition', t('asset.condition'), CONDITIONS.map((c) => ({ value: c, label: t(`condition.${c}`) })))}
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={filters.archived} onChange={(e) => set({ archived: e.target.checked })} />{t('asset.showArchived')}</label>
        </div>
        {list.error ? <ErrorState error={list.error} retry={() => void list.refetch()} /> : !list.data ? <Loading /> : <>
          <DataTable columns={columns} rows={list.data.items} />
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>}
      </div>
      {labels && list.data && <Labels ids={list.data.items.map((a) => a.id)} close={() => setLabels(false)} />}
      {dialog === 'new' && <AssetForm row={null} close={() => setDialog(null)} />}
      {dialog === 'import' && <ImportDialog close={() => setDialog(null)} />}
    </>
  );
}
