import { useState } from 'react';
import { Link } from 'react-router';
import { api, download, query } from '../api/client';
import { Alert, Badge, Button, DataTable, Empty, ErrorState, Loading, PageHeader, Pagination } from '../components/ui';
import { FloorPlan } from '../features/FloorPlan';
import { Attachments } from '../features/Attachments';
import { useOrgMutation, useOrgQuery, useOrgUrl } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n, type MessageKey } from '../i18n';
import type { Asset, Building, Page, Room } from '../types';
import { Tabs } from './OperationPages';

const REPORTS = ['departments', 'maintenance', 'expenses', 'inventory', 'valuation'] as const;

export function ReportsPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const base = useOrgUrl();
  const [name, setName] = useState<(typeof REPORTS)[number]>('departments');
  const report = useOrgQuery<{ columns: string[]; rows: (string | null)[][] }>(`/reports/${name}`);
  const findings = useOrgQuery<{ kind: string; title?: string; count: number; link: string }[]>('/findings');
  const summary = useOrgMutation<void>(async (_, url) => setDraft(await api<{ text: string; source: string }>(`${url}/ai-summary`, 'POST')), () => {});
  const [draft, setDraft] = useState<{ text: string; source: string } | null>(null);
  const cell = (column: string, value: string | null) => {
    if (value === null || value === '') return '—';
    if (column === 'kind') return t(`fin.${value}` as MessageKey);
    if (column === 'result') return t(`inv.${value}` as MessageKey);
    if (column === 'status') return t(`inv.${value}` as MessageKey);
    if (column === 'method') return t(`fin.${value}` as MessageKey);
    return /value|cost|amount/.test(column) ? Number(value).toLocaleString('ru-RU') : value;
  };
  const tabs = REPORTS.filter((r) => r !== 'valuation' || can('valuation.read')).map((r) => [r, `rpt.${r}`] as [typeof r, MessageKey]);
  return (
    <>
      <PageHeader title={t('nav.reports')} about={t('about.reports')} />
      <section className="card mb-5 p-5">
        <h2 className="font-semibold text-navy-900">{t('rpt.findings')}</h2>
        <p className="mb-3 text-xs text-slate-500">{t('rpt.rules')}</p>
        {!findings.data ? <Loading /> : !findings.data.length ? <Empty /> : (
          <ul className="grid gap-2 md:grid-cols-2">
            {findings.data.map((f, i) => <li key={i}><Link to={f.link} className="block rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950 hover:bg-amber-100">
              {t(`rpt.${f.kind}` as MessageKey, { title: f.title ?? '', count: f.count.toLocaleString('ru-RU') })}
            </Link></li>)}
          </ul>
        )}
      </section>
      <section className="card mb-5 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold text-navy-900">{t('rpt.ai')}</h2>
          <Button variant="secondary" busy={summary.isPending} onClick={() => summary.mutate()}>{t('rpt.aiMake')}</Button>
        </div>
        <p className="text-xs text-slate-500">{t('rpt.aiHint')}</p>
        <div className="mt-2"><Alert error={summary.error} /></div>
        {draft && <div className="mt-3 rounded-xl border border-violet-200 bg-violet-50 p-4">
          <Badge tone="amber">{t(draft.source === 'ai' ? 'rpt.aiLabel' : 'rpt.aiDemo')}</Badge>
          <p className="mt-2 text-sm whitespace-pre-wrap">{draft.text}</p>
        </div>}
      </section>
      <Tabs value={name} onChange={setName} items={tabs} />
      <div className="card">
        <div className="flex justify-end gap-2 border-b border-slate-100 p-3">
          {(['xlsx', 'csv'] as const).map((f) => <Button key={f} variant="secondary" onClick={() => void download(query(`${base}/reports/${name}`, { format: f }), `${name}.${f}`)}>{t('ux.export')} {f.toUpperCase()}</Button>)}
        </div>
        {report.error ? <ErrorState error={report.error} /> : !report.data || report.isPlaceholderData ? <Loading /> : !report.data.rows.length ? <Empty /> : (
          <div className="max-h-[32rem] overflow-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-slate-50 text-xs text-slate-500 uppercase"><tr>{report.data.columns.map((c) => <th key={c} className="px-4 py-2.5">{t(`rpt.c_${c}` as MessageKey)}</th>)}</tr></thead>
              <tbody className="divide-y divide-slate-100">{report.data.rows.map((row, i) => <tr key={i}>{row.map((v, j) => <td key={j} className="px-4 py-2">{cell(report.data!.columns[j], v)}</td>)}</tr>)}</tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

interface Entry { id: number; at: string; actor: string | null; action: string; entity_type: string; before: unknown; after: unknown; ip: string | null }

export function AuditPage() {
  const { t } = useI18n();
  const base = useOrgUrl();
  const [filters, setFilters] = useState({ action: '', since: '', until: '' });
  const [page, setPage] = useState(1);
  const list = useOrgQuery<Page<Entry>>('/audit', { ...filters, page });
  const set = (patch: Partial<typeof filters>) => { setFilters({ ...filters, ...patch }); setPage(1); };
  return (
    <>
      <PageHeader title={t('nav.audit')} about={t('about.audit')} action={<span className="flex gap-2">{(['xlsx', 'csv'] as const).map((f) => <Button key={f} variant="secondary" onClick={() => void download(query(`${base}/audit/export`, { ...filters, format: f }), `audit.${f}`)}>{t('ux.export')} {f.toUpperCase()}</Button>)}</span>} />
      <div className="card">
        <div className="flex flex-wrap items-end gap-3 border-b border-slate-100 p-3">
          <input className="input max-w-xs" placeholder={t('common.search')} aria-label={t('ux.what')} value={filters.action} onChange={(e) => set({ action: e.target.value })} />
          {(['since', 'until'] as const).map((k) => <label key={k} className="text-xs text-slate-500">{t(k === 'since' ? 'ux.from' : 'ux.to')}<input type="date" className="input block" value={filters[k]} onChange={(e) => set({ [k]: e.target.value })} /></label>)}
        </div>
        {list.error ? <ErrorState error={list.error} /> : !list.data ? <Loading /> : <>
          <DataTable rows={list.data.items.map((e) => ({ ...e, id: String(e.id) }))} columns={[
            { header: t('ux.date'), cell: (e) => <span className="whitespace-nowrap">{new Date(e.at).toLocaleString('ru-RU')}</span> },
            { header: t('ux.who'), cell: (e) => e.actor ?? '—' },
            { header: t('ux.what'), cell: (e) => <Badge tone="navy">{e.action}</Badge> },
            { header: t('ux.object'), cell: (e) => e.entity_type },
            { header: t('ux.changes'), cell: (e) => (e.before || e.after) ? <details className="max-w-sm text-xs"><summary className="cursor-pointer text-navy-600">{t('ux.open')}</summary><pre className="overflow-x-auto whitespace-pre-wrap">{JSON.stringify({ before: e.before, after: e.after }, null, 1)}</pre></details> : '—' },
            { header: 'IP', cell: (e) => e.ip ?? '—' },
          ]} />
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>}
      </div>
    </>
  );
}

export function FacilitiesPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const [buildingId, setBuildingId] = useState('');
  const [roomId, setRoomId] = useState('');
  const [view, setView] = useState<'list' | 'plan' | 'iso'>('plan');
  const buildings = useOrgQuery<Page<Building & { latitude: string | null; longitude: string | null; total_area: string | null }>>('/buildings', { page_size: 100, active: true });
  const selected = buildings.data?.items.find((b) => b.id === buildingId) ?? buildings.data?.items[0];
  const rooms = useOrgQuery<Page<Room>>('/rooms', { building_id: selected?.id, page_size: 500, active: true }, !!selected);
  const items = useOrgQuery<Page<Asset>>('/assets', { room_id: roomId, page_size: 100 }, !!roomId);
  const floors = [...new Set(rooms.data?.items.map((r) => r.floor))].sort((a, b) => b - a);
  return (
    <>
      <PageHeader title={t('nav.facilities')} about={t('about.facilities')} />
      {!buildings.data ? <Loading /> : !selected ? <Empty /> : <>
        <div className="mb-4 flex flex-wrap gap-2">
          {buildings.data.items.map((b) => <Button key={b.id} variant={b.id === selected.id ? 'primary' : 'secondary'} onClick={() => { setBuildingId(b.id); setRoomId(''); }}>{b.name}</Button>)}
        </div>
        <p className="mb-3 text-sm text-slate-500">
          {selected.address} {selected.latitude && selected.longitude
            ? <a className="text-navy-600 underline" target="_blank" rel="noreferrer" href={`https://www.openstreetmap.org/?mlat=${selected.latitude}&mlon=${selected.longitude}&zoom=17`}>{t('fac.map')}</a>
            : t('fac.noCoords')}
        </p>
        <div className="grid gap-4 lg:grid-cols-[1fr_24rem]">
          <div>
            <Tabs value={view} onChange={setView} items={[['plan', 'fac.plan'], ['iso', 'fac.iso'], ['list', 'fac.list']]} />
            {view !== 'list' ? <FloorPlan key={selected.id} buildingId={selected.id} mode={view} selected={roomId} onSelect={setRoomId} /> : (
          <div className="space-y-3">
            {floors.map((floor) => (
              <section key={floor} className="card p-4">
                <h2 className="mb-2 text-sm font-semibold text-navy-900">{t('fac.floor', { n: floor })}</h2>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {rooms.data!.items.filter((r) => r.floor === floor).sort((a, b) => a.code.localeCompare(b.code)).map((r) => (
                    <button key={r.id} type="button" onClick={() => setRoomId(r.id)} className={`rounded-xl border-2 p-3 text-left transition ${roomId === r.id ? 'border-navy-600 bg-navy-50' : 'border-slate-200 hover:border-navy-500/50'}`}>
                      <b className="block text-navy-900">{r.code}</b><span className="text-xs text-slate-500">{r.name}</span>
                    </button>
                  ))}
                </div>
              </section>
            ))}
            {!floors.length && <Empty />}
          </div>
            )}
          </div>
          <div className="space-y-3">
            <section className="card self-start p-4">
              {!roomId ? <p className="text-sm text-slate-500">{t('fac.pick')}</p> : !items.data ? <Loading /> : <>
                <p className="mb-2 font-semibold text-navy-900">{t('fac.items', { n: items.data.total })}</p>
                <ul className="divide-y divide-slate-100 text-sm">{items.data.items.map((a) => <li key={a.id} className="py-2"><Link className="font-medium text-navy-700 hover:underline" to={`/assets/${a.id}`}>{a.name}</Link><span className="block text-xs text-slate-500">{a.inventory_number}</span></li>)}</ul>
              </>}
            </section>
            <Attachments key={selected.id} kind="building" id={selected.id} manage={can('locations.manage')} />
          </div>
        </div>
      </>}
    </>
  );
}
