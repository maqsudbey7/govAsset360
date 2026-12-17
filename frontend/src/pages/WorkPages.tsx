import jsQR from 'jsqr';
import { Camera, CameraOff, Plus } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import { api, ApiError, query } from '../api/client';
import { AutoForm, nullable } from '../components/AutoForm';
import { Alert, Badge, Button, DataTable, ErrorState, Loading, Modal, PageHeader, Pagination } from '../components/ui';
import { Attachments } from '../features/Attachments';
import { CONDITIONS, useRoomOptions } from '../features/assetForms';
import { ResourceTable, useSource } from '../features/ResourceTable';
import { useOrgMutation, useOrgQuery, useOrgUrl } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n, type MessageKey } from '../i18n';
import type { Asset, Page } from '../types';
import { Tabs } from './OperationPages';

const day = (value: string | null) => (value ? new Date(value).toLocaleDateString('ru-RU') : '—');
const people = (rows: { id: string; name: string }[] | undefined) => (rows ?? []).map((p) => ({ value: p.id, label: p.name }));

// ---------- Inventory ----------
interface Session { id: string; name: string; status: string; due_date: string | null; assigned_to_name: string | null; counts: Record<string, number>; total: number; created_by: string }
interface SessionDetail extends Session { items: { id: string; asset_id: string; asset_name: string; inventory_number: string; result: string; expected_room: string | null; actual_room: string | null; note: string | null }[] }

const resultTone = (r: string) => (r === 'OK' ? 'green' : r === 'PENDING' ? 'slate' : r === 'MISSING' ? 'red' : 'amber');

function Progress({ s }: { s: Session }) {
  const done = s.total - (s.counts.PENDING ?? 0);
  return (
    <div className="min-w-28">
      <div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-navy-600" style={{ width: `${s.total ? (100 * done) / s.total : 0}%` }} /></div>
      <span className="text-xs text-slate-500">{done} / {s.total}</span>
    </div>
  );
}

export function InventoryPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const list = useOrgQuery<Page<Session>>('/inventory', { page });
  const buildings = useSource('buildings', creating);
  const officers = useOrgQuery<{ id: string; name: string }[]>('/people', {}, creating);
  const departments = useOrgQuery<Page<{ id: string; name: string }>>('/departments', { page_size: 200 }, creating);
  const save = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}/inventory`, 'POST', v), () => setCreating(false));
  return (
    <>
      <PageHeader title={t('nav.inventory')} about={t('about.inventory')} action={can('inventory.manage') && <Button onClick={() => { save.reset(); setCreating(true); }}><Plus className="size-4" />{t('inv.new')}</Button>} />
      <div className="card">
        {list.error ? <ErrorState error={list.error} /> : !list.data ? <Loading /> : <>
          <DataTable rows={list.data.items} columns={[
            { header: t('inv.name'), cell: (s) => <Link className="font-medium text-navy-700 hover:underline" to={`/inventory/${s.id}`}>{s.name}</Link> },
            { header: t('inv.officer'), cell: (s) => s.assigned_to_name ?? '—' },
            { header: t('inv.due'), cell: (s) => day(s.due_date) },
            { header: t('inv.progress'), cell: (s) => <Progress s={s} /> },
            { header: t('common.status'), cell: (s) => <Badge tone={s.status === 'APPROVED' ? 'green' : 'amber'}>{t(`inv.${s.status}` as MessageKey)}</Badge> },
          ]} />
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>}
      </div>
      {creating && (
        <Modal title={t('inv.new')} onClose={() => setCreating(false)}>
          <AutoForm busy={save.isPending} error={save.error} onCancel={() => setCreating(false)} onSubmit={(v) => save.mutate(nullable(v))} fields={[
            { name: 'name', label: t('inv.name'), required: true, wide: true },
            { name: 'building_id', label: t('registry.building'), type: 'select', options: buildings },
            { name: 'department_id', label: t('asset.department'), type: 'select', options: (departments.data?.items ?? []).map((d) => ({ value: d.id, label: d.name })) },
            { name: 'assigned_to', label: t('inv.officer'), type: 'select', options: people(officers.data) },
            { name: 'due_date', label: t('inv.due'), type: 'date' },
          ]} />
        </Modal>
      )}
    </>
  );
}

export function InventoryDetailPage() {
  const { id } = useParams();
  const { t } = useI18n();
  const { me, can } = useAuth();
  const [filter, setFilter] = useState('');
  const detail = useOrgQuery<SessionDetail>(`/inventory/${id}`, { result: filter });
  const act = useOrgMutation<string>((action, base) => api(`${base}/inventory/${id}/${action}`, 'POST'), () => {});
  const s = detail.data;
  if (detail.error) return <ErrorState error={detail.error} />;
  if (!s) return <Loading />;
  return (
    <>
      <PageHeader title={s.name} about={s.status === 'OPEN' ? t('inv.submitHint') : undefined} action={<span className="flex flex-wrap gap-2">
        <Badge tone={s.status === 'APPROVED' ? 'green' : 'amber'}>{t(`inv.${s.status}` as MessageKey)}</Badge>
        {s.status === 'OPEN' && can('inventory.scan') && <>
          <Link to={`/scan?session=${s.id}`}><Button>{t('ux.scanQr')}</Button></Link>
          <Button variant="secondary" busy={act.isPending} onClick={() => act.mutate('submit')}>{t('inv.submit')}</Button>
        </>}
        {s.status === 'SUBMITTED' && can('inventory.approve') && s.created_by !== me?.id && <Button busy={act.isPending} onClick={() => act.mutate('approve')}>{t('inv.approve')}</Button>}
      </span>} />
      <div className="mb-3"><Alert error={act.error} /></div>
      <div className="mb-4 flex flex-wrap gap-2">
        {['', 'OK', 'PENDING', 'MISPLACED', 'CONDITION', 'MISSING'].map((r) => (
          <Button key={r} variant={filter === r ? 'primary' : 'secondary'} onClick={() => setFilter(r)}>
            {r ? `${t(`inv.${r}` as MessageKey)}: ${s.counts[r] ?? 0}` : `${t('common.all')}: ${s.total}`}
          </Button>
        ))}
      </div>
      <div className="card">
        <DataTable rows={s.items} columns={[
          { header: t('mnt.asset'), cell: (i) => <><Link className="font-medium text-navy-700 hover:underline" to={`/assets/${i.asset_id}`}>{i.asset_name}</Link><code className="block text-xs text-slate-500">{i.inventory_number}</code></> },
          { header: t('inv.expected'), cell: (i) => i.expected_room ?? '—' },
          { header: t('inv.actual'), cell: (i) => i.actual_room ?? '—' },
          { header: t('inv.result'), cell: (i) => <Badge tone={resultTone(i.result)}>{t(`inv.${i.result}` as MessageKey)}</Badge> },
          { header: t('wh.note'), cell: (i) => i.note ?? '' },
        ]} />
      </div>
    </>
  );
}

// ---------- Scanning, with an offline queue ----------
interface Queued { url: string; body: Record<string, unknown> }
const QUEUE = 'govasset.scans';
const readQueue = (): Queued[] => JSON.parse(localStorage.getItem(QUEUE) ?? '[]');
const writeQueue = (q: Queued[]) => localStorage.setItem(QUEUE, JSON.stringify(q));

function useOfflineQueue() {
  const [pending, setPending] = useState(() => readQueue().length);
  const [rejected, setRejected] = useState(0);
  const flush = useCallback(async () => {
    const left: Queued[] = [];
    let failed = 0;
    for (const item of readQueue()) {
      try {
        await api(item.url, 'POST', item.body);
      } catch (error) {
        // Network problems are retried later; a server rejection is a real conflict.
        if (error instanceof ApiError && error.status === 0) left.push(item);
        else failed += 1;
      }
    }
    writeQueue(left);
    setPending(left.length);
    setRejected((n) => n + failed);
  }, []);
  useEffect(() => {
    void flush();
    window.addEventListener('online', flush);
    return () => window.removeEventListener('online', flush);
  }, [flush]);
  const add = (item: Queued) => { const q = [...readQueue(), item]; writeQueue(q); setPending(q.length); };
  return { pending, rejected, add };
}

function CameraReader({ onCode }: { onCode: (code: string) => void }) {
  const { t } = useI18n();
  const video = useRef<HTMLVideoElement>(null);
  const [on, setOn] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!on) return;
    let stream: MediaStream | undefined;
    let timer = 0;
    let stopped = false;
    const canvas = document.createElement('canvas');
    navigator.mediaDevices?.getUserMedia({ video: { facingMode: 'environment' } }).then((media) => {
      if (stopped) { media.getTracks().forEach((x) => x.stop()); return; }
      stream = media;
      video.current!.srcObject = media;
      void video.current!.play();
      const tick = () => {
        const v = video.current;
        if (v?.videoWidth) {
          canvas.width = v.videoWidth; canvas.height = v.videoHeight;
          const context = canvas.getContext('2d', { willReadFrequently: true })!;
          context.drawImage(v, 0, 0);
          const found = jsQR(context.getImageData(0, 0, canvas.width, canvas.height).data, canvas.width, canvas.height);
          if (found?.data) { setOn(false); onCode(found.data); return; }
        }
        timer = window.setTimeout(tick, 200);
      };
      tick();
    }).catch(() => { setFailed(true); setOn(false); });
    if (!navigator.mediaDevices) { setFailed(true); setOn(false); }
    return () => { stopped = true; window.clearTimeout(timer); stream?.getTracks().forEach((x) => x.stop()); };
  }, [on, onCode]);
  return (
    <div className="space-y-3">
      {failed && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t('inv.noCamera')}</p>}
      {on && <video ref={video} muted playsInline className="aspect-square w-full rounded-2xl bg-black object-cover" />}
      <Button className="w-full" onClick={() => { setFailed(false); setOn(!on); }}>{on ? <CameraOff className="size-4" /> : <Camera className="size-4" />}{t(on ? 'inv.stopCamera' : 'inv.startCamera')}</Button>
    </div>
  );
}

export function ScanPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const base = useOrgUrl();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [session, setSession] = useState(params.get('session') ?? '');
  const [code, setCode] = useState('');
  const [typed, setTyped] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState('');
  const [verified, setVerified] = useState('');
  const photo = useOrgMutation<File>((file, url) => { const form = new FormData(); form.append('file', file); return api(`${url}/assets/${verified}/files`, 'POST', form); }, () => setVerified(''));
  const [busy, setBusy] = useState(false);
  const queue = useOfflineQueue();
  const sessions = useOrgQuery<Page<Session>>('/inventory', { page_size: 100 }, can('inventory.scan'));
  const rooms = useRoomOptions(!!code && !!session);

  const found = useCallback((value: string) => {
    setError(null); setDone(''); setVerified(''); setCode(value);
    if (!session) api<Asset>(query(`${base}/lookup`, { code: value })).then((a) => navigate(`/assets/${a.id}`)).catch(setError);
  }, [session, base, navigate]);

  const record = async (values: Record<string, unknown>) => {
    const item = { url: `${base}/inventory/${session}/scan`, body: { ...values, code, scanned_at: new Date().toISOString() } };
    setBusy(true); setError(null);
    try {
      const result = await api<{ result: string; asset_name: string; asset_id: string }>(item.url, 'POST', item.body);
      setDone(`${result.asset_name}: ${t(`inv.${result.result}` as MessageKey)}`);
      setCode(''); setTyped(''); setVerified(result.asset_id);
    } catch (e) {
      if (e instanceof ApiError && e.status === 0) { queue.add(item); setCode(''); setTyped(''); }
      else setError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-md">
      <PageHeader title={t('nav.scan')} about={t('about.scan')} />
      <div className="card space-y-4 p-4">
        {queue.pending > 0 && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t('inv.queued', { count: queue.pending })}</p>}
        {queue.rejected > 0 && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{t('inv.syncFailed', { count: queue.rejected })}</p>}
        {can('inventory.scan') && (
          <label className="block text-sm font-medium">{t('inv.session')}
            <select className="input mt-1" value={session} onChange={(e) => { setSession(e.target.value); setCode(''); }}>
              <option value="">{t('inv.justLook')}</option>
              {sessions.data?.items.filter((s) => s.status === 'OPEN').map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
        )}
        <CameraReader onCode={found} />
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (typed.trim()) found(typed.trim()); }}>
          <input className="input" placeholder={t('inv.manual')} aria-label={t('inv.manual')} value={typed} onChange={(e) => setTyped(e.target.value)} />
          <Button type="submit" variant="secondary">{t('ux.open')}</Button>
        </form>
        <Alert error={error} success={done || undefined} />
        {verified && can('assets.manage') && (
          <label className="block text-sm font-medium">{t('ux.photos')}
            <input type="file" accept="image/*" capture="environment" className="input mt-1" disabled={photo.isPending}
              onChange={(e) => { const file = e.target.files?.[0]; if (file) photo.mutate(file); e.target.value = ''; }} />
          </label>
        )}
        <Alert error={photo.error} />
        {code && session && (
          <div className="border-t border-slate-100 pt-4">
            <p className="mb-3 font-mono text-sm break-all">{code.startsWith('GA1.') ? 'QR ✓' : code}</p>
            <AutoForm key={code} busy={busy} error={null} submit={t('inv.record')} onCancel={() => setCode('')}
              onSubmit={(v) => void record({ ...nullable(v), missing: v.missing === true })}
              fields={[
                { name: 'actual_room_id', label: t('inv.foundIn'), type: 'select', options: rooms, wide: true },
                { name: 'actual_condition', label: t('inv.condition'), type: 'select', wide: true, options: CONDITIONS.map((c) => ({ value: c, label: t(`condition.${c}`) })) },
                { name: 'note', label: t('wh.note'), wide: true },
                { name: 'missing', label: t('inv.missing'), type: 'checkbox' },
              ]} />
          </div>
        )}
      </div>
    </div>
  );
}

// ---------- Maintenance ----------
interface Work { id: string; asset_id: string; title: string; description: string | null; priority: string; status: string; asset_name: string; inventory_number: string; assignee_name: string | null; reported_by_name: string; deadline: string | null; next: string[] }
interface WorkDetail extends Work { parts_cost: string; labor_cost: string | null; service_cost: string | null; completion_note: string | null; parts: { name: string; quantity: string }[]; log: { status: string; note: string | null; actor: string; at: string }[] }

const workTone = (s: string) => (s === 'VERIFIED' ? 'green' : s === 'REJECTED' ? 'slate' : s === 'COMPLETED' ? 'navy' : 'amber');
const priorityTone = (p: string) => (p === 'URGENT' ? 'red' : p === 'HIGH' ? 'amber' : 'slate');

export function FaultForm({ assetId, close }: { assetId?: string; close: () => void }) {
  const { t } = useI18n();
  const save = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}/maintenance`, 'POST', { ...v, ...(assetId ? { asset_id: assetId } : {}) }), close);
  return (
    <Modal title={t('ux.reportFault')} onClose={close}>
      <AutoForm busy={save.isPending} error={save.error} onCancel={close} initial={{ priority: 'MEDIUM' }} onSubmit={(v) => {
        const body = nullable(v);
        if (!body.deadline) delete body.deadline;
        save.mutate(body);
      }} fields={[
        ...(assetId ? [] : [{ name: 'asset_id', label: t('mnt.asset'), type: 'remote' as const, source: 'assets' as const, required: true, wide: true }]),
        { name: 'title', label: t('mnt.title'), required: true, wide: true },
        { name: 'priority', label: t('mnt.priority'), type: 'select', required: true, options: ['LOW', 'MEDIUM', 'HIGH', 'URGENT'].map((p) => ({ value: p, label: t(`mnt.${p}` as MessageKey) })) },
        { name: 'deadline', label: t('mnt.deadline'), type: 'date' },
        { name: 'description', label: t('mnt.description'), type: 'textarea', wide: true },
      ]} />
    </Modal>
  );
}

export function MaintenancePage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const [tab, setTab] = useState<'work' | 'schedules'>('work');
  const [status, setStatus] = useState('OPEN');
  const [mine, setMine] = useState(false);
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const list = useOrgQuery<Page<Work>>('/maintenance', { status, page, mine: mine || undefined }, tab === 'work');
  const open = useOrgMutation<string>((id, base) => api(`${base}/schedules/${id}/open`, 'POST'), () => setTab('work'));
  return (
    <>
      <PageHeader title={t('nav.maintenance')} about={t(tab === 'work' ? 'about.maintenance' : 'about.schedules')} action={can('maintenance.report') && <Button onClick={() => setCreating(true)}><Plus className="size-4" />{t('ux.reportFault')}</Button>} />
      <Tabs value={tab} onChange={setTab} items={[['work', 'mnt.work'], ['schedules', 'mnt.schedules']]} />
      {tab === 'work' ? (
        <div className="card">
          <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 p-3">
            <select className="input w-auto!" aria-label={t('common.status')} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
              <option value="OPEN">{t('mnt.openOnly')}</option>
              {['REPORTED', 'APPROVED', 'ASSIGNED', 'IN_PROGRESS', 'WAITING_FOR_PARTS', 'COMPLETED', 'VERIFIED', 'REJECTED'].map((s) => <option key={s} value={s}>{t(`mnt.${s}` as MessageKey)}</option>)}
              <option value="">{t('common.all')}</option>
            </select>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={mine} onChange={(e) => { setMine(e.target.checked); setPage(1); }} />{t('mnt.mine')}</label>
          </div>
          {list.error ? <ErrorState error={list.error} /> : !list.data ? <Loading /> : <>
            <DataTable rows={list.data.items} columns={[
              { header: t('mnt.title'), cell: (w) => <><Link className="font-medium text-navy-700 hover:underline" to={`/maintenance/${w.id}`}>{w.title}</Link><span className="block text-xs text-slate-500">{w.inventory_number} · {w.asset_name}</span></> },
              { header: t('mnt.priority'), cell: (w) => <Badge tone={priorityTone(w.priority)}>{t(`mnt.${w.priority}` as MessageKey)}</Badge> },
              { header: t('mnt.technician'), cell: (w) => w.assignee_name ?? '—' },
              { header: t('mnt.deadline'), cell: (w) => day(w.deadline) },
              { header: t('common.status'), cell: (w) => <Badge tone={workTone(w.status)}>{t(`mnt.${w.status}` as MessageKey)}</Badge> },
            ]} />
            <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
          </>}
        </div>
      ) : (
        <>
          <div className="mb-3"><Alert error={open.error} /></div>
          <ResourceTable path="/schedules" manage={can('maintenance.manage')} createLabel="mnt.newSchedule" specs={[
            { name: 'title', label: 'mnt.title', required: true }, { name: 'asset_id', label: 'mnt.asset', source: 'assets', required: true },
            { name: 'interval_days', label: 'mnt.every', type: 'number', required: true }, { name: 'next_due', label: 'mnt.next', type: 'date', required: true },
          ]} rowActions={(r) => can('maintenance.manage') ? <Button variant="link" onClick={() => open.mutate(r.id)}>{t('mnt.openNow')}</Button> : null} />
        </>
      )}
      {creating && <FaultForm close={() => setCreating(false)} />}
    </>
  );
}

export function WorkDetailPage() {
  const { id } = useParams();
  const { t } = useI18n();
  const { can } = useAuth();
  const detail = useOrgQuery<WorkDetail>(`/maintenance/${id}`);
  const [step, setStep] = useState('');
  const [part, setPart] = useState(false);
  const technicians = useOrgQuery<{ id: string; name: string }[]>('/people', {}, step === 'ASSIGNED');
  const items = useSource('stock-items', part);
  const stores = useSource('warehouses', part);
  const move = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}/maintenance/${id}/status`, 'POST', { status: step, ...v }), () => setStep(''));
  const issue = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}/stock/movements`, 'POST', { kind: 'ISSUE', maintenance_id: id, ...v }), () => setPart(false));
  const w = detail.data;
  if (detail.error) return <ErrorState error={detail.error} />;
  if (!w) return <Loading />;
  const done = step === 'COMPLETED';
  return (
    <>
      <PageHeader title={w.title} action={<span className="flex flex-wrap gap-2">
        <Badge tone={workTone(w.status)}>{t(`mnt.${w.status}` as MessageKey)}</Badge>
        {w.next.map((n) => <Button key={n} variant={n === 'REJECTED' ? 'secondary' : 'primary'} onClick={() => { move.reset(); setStep(n); }}>→ {t(`mnt.${n}` as MessageKey)}</Button>)}
      </span>} />
      <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-4">
          <section className="card grid gap-3 p-5 sm:grid-cols-2">
            {([['mnt.asset', <Link className="text-navy-700 hover:underline" to={`/assets/${w.asset_id}`}>{w.inventory_number} · {w.asset_name}</Link>], ['mnt.priority', t(`mnt.${w.priority}` as MessageKey)], ['mnt.technician', w.assignee_name], ['mnt.deadline', day(w.deadline)], ['mnt.description', w.description], ['mnt.result', w.completion_note], ['mnt.labor', w.labor_cost], ['mnt.service', w.service_cost]] as const).map(([label, value]) => (
              <div key={label}><p className="text-xs text-slate-500">{t(label)}</p><div className="text-sm">{value ?? '—'}</div></div>
            ))}
          </section>
          <section className="card p-5">
            <div className="mb-2 flex items-center justify-between gap-2">
              <h2 className="font-semibold text-navy-900">{t('mnt.parts')}</h2>
              {can('warehouse.manage') && !['VERIFIED', 'REJECTED'].includes(w.status) && <Button variant="secondary" onClick={() => { issue.reset(); setPart(true); }}>{t('mnt.usePart')}</Button>}
            </div>
            {w.parts.length ? <ul className="text-sm">{w.parts.map((p, i) => <li key={i}>{p.name} × {Number(p.quantity)}</li>)}</ul> : <p className="text-sm text-slate-500">—</p>}
          </section>
          <Attachments kind="maintenance" id={w.id} manage={can('maintenance.report')} labels />
        </div>
        <section className="card self-start p-5">
          <h2 className="mb-3 font-semibold text-navy-900">{t('mnt.journal')}</h2>
          <ol className="space-y-3 border-l-2 border-navy-100 pl-4">
            {w.log.map((l, i) => <li key={i} className="text-sm"><p className="font-medium">{t(`mnt.${l.status}` as MessageKey)}</p><p className="text-xs text-slate-500">{new Date(l.at).toLocaleString('ru-RU')} · {l.actor}</p>{l.note && <p className="text-xs italic">{l.note}</p>}</li>)}
          </ol>
        </section>
      </div>
      {step && (
        <Modal title={t(`mnt.${step}` as MessageKey)} onClose={() => setStep('')}>
          <AutoForm key={step} busy={move.isPending} error={move.error} submit={t('common.confirm')} onCancel={() => setStep('')} onSubmit={(v) => {
            const body = nullable(v);
            for (const key of Object.keys(body)) if (body[key] === null) delete body[key];
            move.mutate(body);
          }} fields={[
            ...(step === 'ASSIGNED' ? [
              { name: 'assignee_id', label: t('mnt.technician'), type: 'select' as const, required: true, options: people(technicians.data), wide: true },
              { name: 'deadline', label: t('mnt.deadline'), type: 'date' as const },
              { name: 'provider', label: t('mnt.provider') },
            ] : []),
            ...(done ? [
              { name: 'completion_note', label: t('mnt.result'), type: 'textarea' as const, wide: true },
              { name: 'labor_cost', label: t('mnt.labor'), type: 'number' as const },
              { name: 'service_cost', label: t('mnt.service'), type: 'number' as const },
            ] : []),
            { name: 'note', label: t('request.note'), type: 'textarea', wide: true },
          ]} />
        </Modal>
      )}
      {part && (
        <Modal title={t('mnt.usePart')} onClose={() => setPart(false)}>
          <AutoForm busy={issue.isPending} error={issue.error} onCancel={() => setPart(false)} onSubmit={(v) => issue.mutate(nullable(v))} fields={[
            { name: 'item_id', label: t('wh.item'), type: 'select', required: true, options: items, wide: true },
            { name: 'warehouse_id', label: t('wh.store'), type: 'select', required: true, options: stores },
            { name: 'quantity', label: t('wh.qty'), type: 'number', required: true },
            { name: 'unit_cost', label: t('wh.price'), type: 'number' },
          ]} />
        </Modal>
      )}
    </>
  );
}
