import { useState, type ReactNode } from 'react';
import { api } from '../api/client';
import { AutoForm, nullable } from '../components/AutoForm';
import { Alert, Badge, Button, DataTable, Empty, ErrorState, Loading, Modal, PageHeader, Pagination } from '../components/ui';
import { Attachments } from '../features/Attachments';
import { ResourceTable, useSource, type Spec } from '../features/ResourceTable';
import { useOrgMutation, useOrgQuery } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n, type MessageKey } from '../i18n';
import type { Page } from '../types';

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: [T, MessageKey][] }) {
  const { t } = useI18n();
  return (
    <div role="tablist" className="mb-4 inline-flex flex-wrap gap-1 rounded-2xl bg-white p-1 shadow-xs ring-1 ring-slate-200">
      {items.map(([key, label]) => <button key={key} type="button" role="tab" aria-selected={value === key} onClick={() => onChange(key)}
        className={`rounded-xl px-4 py-2 text-sm font-medium ${value === key ? 'bg-navy-600 text-white' : 'text-slate-600 hover:bg-navy-50'}`}>{t(label)}</button>)}
    </div>
  );
}

const money = (value: unknown) => Number(value).toLocaleString('ru-RU');
const codes = (prefix: string, ...values: string[]) => ({ prefix, values });

// ---------- Warehouse ----------
interface Stock { id: string; item: string; unit: string; warehouse: string; quantity: string; low: boolean }
interface Movement { id: string; item: string; warehouse: string; kind: string; quantity: string; note: string | null; actor: string; at: string }

function StockMoveForm({ close }: { close: () => void }) {
  const { t } = useI18n();
  const items = useSource('stock-items', true);
  const stores = useSource('warehouses', true);
  const save = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}/stock/movements`, 'POST', v), close);
  return (
    <Modal title={t('wh.move')} onClose={close}>
      <AutoForm busy={save.isPending} error={save.error} onCancel={close} initial={{ kind: 'RECEIPT' }}
        onSubmit={(v) => save.mutate(nullable(v))}
        fields={[
          { name: 'kind', label: t('wh.kind'), type: 'select', required: true, options: ['RECEIPT', 'ISSUE', 'TRANSFER', 'ADJUSTMENT'].map((k) => ({ value: k, label: t(`wh.${k}` as MessageKey) })) },
          { name: 'item_id', label: t('wh.item'), type: 'select', required: true, options: items },
          { name: 'warehouse_id', label: t('wh.store'), type: 'select', required: true, options: stores },
          { name: 'target_warehouse_id', label: t('wh.target'), type: 'select', options: stores },
          { name: 'quantity', label: t('wh.qty'), type: 'number', required: true },
          { name: 'unit_cost', label: t('wh.price'), type: 'number' },
          { name: 'note', label: t('wh.note'), wide: true },
        ]} />
    </Modal>
  );
}

export function WarehousePage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const manage = can('warehouse.manage');
  const [tab, setTab] = useState<'stock' | 'movements' | 'items' | 'stores'>('stock');
  const [moving, setMoving] = useState(false);
  const [page, setPage] = useState(1);
  const stock = useOrgQuery<Stock[]>('/stock', {}, tab === 'stock');
  const moves = useOrgQuery<Page<Movement>>('/stock/movements', { page }, tab === 'movements');
  return (
    <>
      <PageHeader title={t('nav.warehouse')} about={t('about.warehouse')} action={manage && <Button onClick={() => setMoving(true)}>{t('wh.move')}</Button>} />
      <Tabs value={tab} onChange={setTab} items={[['stock', 'wh.stock'], ['movements', 'wh.movements'], ['items', 'wh.items'], ['stores', 'wh.stores']]} />
      {tab === 'stock' && <div className="card">{stock.error ? <ErrorState error={stock.error} /> : !stock.data ? <Loading /> : <DataTable rows={stock.data} columns={[
        { header: t('wh.item'), cell: (s) => <span className="font-medium">{s.item}</span> },
        { header: t('wh.store'), cell: (s) => s.warehouse },
        { header: t('wh.qty'), cell: (s) => `${money(s.quantity)} ${s.unit}` },
        { header: t('common.status'), cell: (s) => <Badge tone={s.low ? 'red' : 'green'}>{t(s.low ? 'wh.low' : 'wh.enough')}</Badge> },
      ]} />}</div>}
      {tab === 'movements' && <div className="card">{!moves.data ? <Loading /> : <>
        <DataTable rows={moves.data.items} columns={[
          { header: t('ux.date'), cell: (m) => new Date(m.at).toLocaleDateString('ru-RU') },
          { header: t('wh.kind'), cell: (m) => t(`wh.${m.kind}` as MessageKey) },
          { header: t('wh.item'), cell: (m) => m.item },
          { header: t('wh.store'), cell: (m) => m.warehouse },
          { header: t('wh.qty'), cell: (m) => <span className={Number(m.quantity) < 0 ? 'text-red-700' : 'text-emerald-700'}>{money(m.quantity)}</span> },
          { header: t('ux.who'), cell: (m) => m.actor },
        ]} />
        <Pagination page={moves.data.page} pageSize={moves.data.page_size} total={moves.data.total} onPage={setPage} />
      </>}</div>}
      {tab === 'items' && <ResourceTable key="items" path="/stock-items" manage={manage} createLabel="ux.add" specs={[
        { name: 'code', label: 'common.code', required: true }, { name: 'name', label: 'common.name', required: true },
        { name: 'group_name', label: 'wh.group' }, { name: 'unit', label: 'wh.unit', initial: 'dona', required: true },
        { name: 'min_level', label: 'wh.min', type: 'number', initial: '0', required: true }, { name: 'supplier', label: 'wh.supplier' },
      ]} />}
      {tab === 'stores' && <ResourceTable key="stores" path="/warehouses" manage={manage} createLabel="ux.add" specs={[
        { name: 'code', label: 'common.code', required: true }, { name: 'name', label: 'common.name', required: true },
        { name: 'building_id', label: 'registry.building', source: 'buildings' },
      ]} />}
      {moving && <StockMoveForm close={() => setMoving(false)} />}
    </>
  );
}

// ---------- Vehicles ----------
export function VehiclesPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const manage = can('vehicles.manage');
  const [tab, setTab] = useState<'vehicles' | 'fuel'>('vehicles');
  return (
    <>
      <PageHeader title={t('nav.vehicles')} about={t('about.vehicles')} />
      <Tabs value={tab} onChange={setTab} items={[['vehicles', 'fleet.vehicles'], ['fuel', 'fleet.fuel']]} />
      {tab === 'vehicles' ? <ResourceTable key="v" path="/vehicles" manage={manage} createLabel="fleet.newVehicle" specs={[
        { name: 'plate', label: 'fleet.plate', required: true }, { name: 'asset_id', label: 'mnt.asset', source: 'assets', required: true },
        { name: 'vehicle_type', label: 'fleet.type' }, { name: 'driver_id', label: 'fleet.driver', source: 'employees' },
        { name: 'mileage', label: 'fleet.mileage', type: 'number' }, { name: 'insurance_until', label: 'fleet.insurance', type: 'date' },
        { name: 'inspection_until', label: 'fleet.inspection', type: 'date' }, { name: 'vin', label: 'fleet.vin', hidden: true },
      ]} /> : <ResourceTable key="f" path="/fuel" manage={manage} createLabel="fleet.newFuel" specs={[
        { name: 'vehicle_id', label: 'fleet.plate', source: 'vehicles', required: true }, { name: 'on_date', label: 'ux.date', type: 'date', required: true },
        { name: 'litres', label: 'fleet.litres', type: 'number', required: true }, { name: 'cost', label: 'fleet.cost', type: 'number' },
        { name: 'mileage', label: 'fleet.mileage', type: 'number' },
      ]} />}
    </>
  );
}

// ---------- Contracts and expenses ----------
export function ContractsPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const act = useOrgMutation<[string, string]>(([id, action], base) => api(`${base}/contracts/${id}/${action}`, 'POST'), () => {});
  const [files, setFiles] = useState<string | null>(null);
  const specs: Spec[] = [
    { name: 'number', label: 'fin.number', required: true }, { name: 'contract_type', label: 'fin.type', required: true },
    { name: 'provider', label: 'fin.provider', required: true }, { name: 'start_date', label: 'fin.start', type: 'date', required: true },
    { name: 'end_date', label: 'fin.end', type: 'date', required: true }, { name: 'amount', label: 'fin.amount', type: 'number' },
    { name: 'currency', label: 'fin.currency', initial: 'UZS', required: true },
    { name: 'asset_id', label: 'mnt.asset', source: 'assets', hidden: true }, { name: 'scope', label: 'fin.scope', type: 'textarea', wide: true, hidden: true },
  ];
  return (
    <>
      <PageHeader title={t('nav.contracts')} about={t('about.contracts')} />
      <div className="mb-3"><Alert error={act.error} /></div>
      <ResourceTable path="/contracts" manage={can('contracts.manage')} createLabel="fin.newContract" specs={specs}
        editable={(r) => r.status === 'DRAFT'}
        rowActions={(r) => <>
          <Button variant="link" onClick={() => setFiles(r.id)}>{t('ux.photos')}</Button>
          <Badge tone={r.status === 'APPROVED' ? 'green' : r.status === 'DRAFT' ? 'amber' : 'slate'}>{t(`fin.${r.status}` as MessageKey)}</Badge>
          {can('contracts.approve') && r.status === 'DRAFT' && <Button variant="link" onClick={() => act.mutate([r.id, 'approve'])}>{t('fin.approve')}</Button>}
          {can('contracts.approve') && r.status === 'APPROVED' && <Button variant="link" onClick={() => act.mutate([r.id, 'terminate'])}>{t('fin.terminate')}</Button>}
        </>} />
      {files && <Modal title={t('ux.photos')} onClose={() => setFiles(null)}><Attachments kind="contract" id={files} manage={can('contracts.manage')} /></Modal>}
    </>
  );
}

const EXPENSE_KINDS = ['REPAIR', 'MAINTENANCE', 'SPARE_PARTS', 'SERVICE', 'INSURANCE', 'OTHER'];

export function ExpensesPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const summary = useOrgQuery<{ kind: string; currency: string; total: string }[]>('/expense-summary');
  const link = useOrgQuery<{ configured: boolean }>('/accounting');
  const [sent, setSent] = useState<number | null>(null);
  const send = useOrgMutation<void>(async (_, base) => setSent((await api<{ sent: number }>(`${base}/accounting/send`, 'POST')).sent), () => {});
  return (
    <>
      <PageHeader title={t('nav.expenses')} about={t('about.expenses')} action={link.data?.configured && can('expenses.manage') && <Button variant="secondary" busy={send.isPending} onClick={() => send.mutate()}>{t('fin.send')}</Button>} />
      {(send.error || sent !== null) && <div className="mb-3"><Alert error={send.error} success={sent === null ? undefined : t('fin.sent', { count: sent })} /></div>}
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        {summary.data?.map((s) => <div key={s.kind + s.currency} className="card p-4"><p className="text-sm text-slate-500">{t(`fin.${s.kind}` as MessageKey)}</p><p className="mt-1 text-xl font-bold text-navy-900">{money(s.total)} <span className="text-xs text-slate-400">{s.currency}</span></p></div>)}
      </div>
      <ResourceTable path="/expenses" manage={can('expenses.manage')} createLabel="fin.newExpense" specs={[
        { name: 'on_date', label: 'ux.date', type: 'date', required: true }, { name: 'kind', label: 'fin.kind', codes: codes('fin', ...EXPENSE_KINDS), required: true },
        { name: 'amount', label: 'fin.amount', type: 'number', required: true }, { name: 'currency', label: 'fin.currency', initial: 'UZS', required: true },
        { name: 'description', label: 'fin.note' }, { name: 'asset_id', label: 'mnt.asset', source: 'assets' },
        { name: 'contract_id', label: 'fin.number', source: 'contracts', hidden: true },
      ]} />
    </>
  );
}

export function ValuationPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  return (
    <>
      <PageHeader title={t('nav.valuation')} about={t('about.valuation')} />
      <ResourceTable path="/depreciation" manage={can('valuation.manage')} createLabel="fin.newRule" specs={[
        { name: 'category_id', label: 'asset.category', source: 'categories', required: true },
        { name: 'method', label: 'fin.method', codes: codes('fin', 'STRAIGHT_LINE', 'DECLINING'), required: true },
        { name: 'useful_life_months', label: 'fin.life', type: 'number', required: true },
        { name: 'residual_percent', label: 'fin.residual', type: 'number', initial: '0', required: true },
        { name: 'annual_rate_percent', label: 'fin.rate', type: 'number' },
      ]} />
    </>
  );
}

// ---------- Integrations and help ----------
export function IntegrationsPage() {
  const { t } = useI18n();
  const list = useOrgQuery<{ key: string; status: string }[]>('/integrations');
  return (
    <>
      <PageHeader title={t('nav.integrations')} about={t('about.integrations')} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {!list.data ? <Loading /> : list.data.map((i) => <div key={i.key} className="card flex items-center justify-between gap-3 p-5">
          <span className="font-medium">{t(`intg.${i.key}` as MessageKey)}</span>
          <Badge tone={i.status === 'CONFIGURED' ? 'green' : 'slate'}>{t(`intg.${i.status}` as MessageKey)}</Badge>
        </div>)}
      </div>
    </>
  );
}

export function HelpPage() {
  const { t } = useI18n();
  const steps: ReactNode[] = [1, 2, 3, 4].map((n) => (
    <li key={n} className="card p-5">
      <h2 className="font-semibold text-navy-900">{t(`help.s${n}t` as MessageKey)}</h2>
      <p className="mt-1 text-sm text-slate-600">{t(`help.s${n}` as MessageKey)}</p>
    </li>
  ));
  return (
    <>
      <PageHeader title={t('nav.help')} about={t('help.intro')} />
      {steps.length ? <ol className="grid gap-3 md:grid-cols-2">{steps}</ol> : <Empty />}
    </>
  );
}
