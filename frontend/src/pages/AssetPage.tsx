import { FileText } from 'lucide-react';
import { useEffect, useState, type ReactNode } from 'react';
import { useParams } from 'react-router';
import { api, blob, download } from '../api/client';
import { AutoForm } from '../components/AutoForm';
import { Alert, Badge, Button, Empty, ErrorState, Loading, Modal, PageHeader } from '../components/ui';
import { AssetExtras } from '../features/AssetExtras';
import { AssetForm, RequestForm, type RequestKind } from '../features/assetForms';
import { useOrgMutation, useOrgQuery, useOrgUrl } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n, type MessageKey } from '../i18n';
import type { Asset, AssetEvent, AssetFile } from '../types';
import { statusTone } from './AssetsPage';

function Photo({ path, alt }: { path: string; alt: string }) {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    let created: string | undefined;
    let cancelled = false;
    blob(path).then((b) => { if (!cancelled) setUrl((created = URL.createObjectURL(b))); }).catch(() => undefined);
    return () => { cancelled = true; if (created) URL.revokeObjectURL(created); };
  }, [path]);
  return url ? <img src={url} alt={alt} className="h-32 w-full rounded-md object-cover" /> : <div className="h-32 animate-pulse rounded-md bg-slate-100" />;
}

function Files({ asset }: { asset: Asset }) {
  const { t } = useI18n();
  const { can } = useAuth();
  const base = `${useOrgUrl()}/assets/${asset.id}/files`;
  const files = useOrgQuery<AssetFile[]>(`/assets/${asset.id}/files`);
  const upload = useOrgMutation<File>((file) => { const form = new FormData(); form.append('file', file); return api(base, 'POST', form); }, () => {});
  const remove = useOrgMutation<string>((id) => api(`${base}/${id}`, 'DELETE'), () => {});
  const manage = can('assets.manage') && !asset.archived_at;
  return (
    <section className="card p-4">
      <h2 className="mb-3 text-sm font-semibold text-navy-900">{t('asset.files')}</h2>
      {manage && (
        <label className="mb-3 block text-sm">
          <span className="mb-1 block text-xs text-slate-500">{t('asset.upload')} — {t('asset.uploadHint')}</span>
          <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" className="input" disabled={upload.isPending}
            onChange={(e) => { const file = e.target.files?.[0]; if (file) upload.mutate(file); e.target.value = ''; }} />
        </label>
      )}
      <Alert error={upload.error ?? remove.error} />
      {!files.data?.length ? <Empty /> : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {files.data.map((f) => (
            <li key={f.id} className="rounded-md border border-slate-200 p-2">
              {f.kind === 'photo' ? <Photo path={`${base}/${f.id}`} alt={f.filename} /> : <div className="flex h-32 items-center justify-center rounded-md bg-slate-50"><FileText className="size-10 text-slate-400" /></div>}
              <p className="mt-1 truncate text-xs" title={f.filename}>{f.filename}</p>
              <div className="flex gap-3">
                <Button variant="link" onClick={() => void download(`${base}/${f.id}`, f.filename)}>{t('asset.download')}</Button>
                {manage && <Button variant="link" className="text-red-700!" onClick={() => remove.mutate(f.id)}>{t('asset.remove')}</Button>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

const FIELD_LABELS: Record<string, MessageKey> = {
  inventory_number: 'asset.inventoryNumber', name: 'common.name', category_id: 'asset.category', department_id: 'asset.department', room_id: 'asset.room', employee_id: 'asset.employee', status: 'common.status', condition: 'asset.condition', description: 'asset.description', manufacturer: 'asset.manufacturer', model: 'asset.model', serial_number: 'asset.serial', acquisition_date: 'asset.acquired', acquisition_value: 'asset.value', currency: 'org.currency', supplier: 'asset.supplier', warranty_until: 'asset.warranty', warranty_notes: 'asset.warrantyNotes', notes: 'asset.notes', request: 'request.kind',
};

function History({ assetId }: { assetId: string }) {
  const { t, locale } = useI18n();
  const events = useOrgQuery<AssetEvent[]>(`/assets/${assetId}/history`);
  const date = new Intl.DateTimeFormat(locale === 'en' ? 'en-GB' : locale === 'ru' ? 'ru-RU' : 'uz-UZ', { dateStyle: 'medium', timeStyle: 'short' });
  const value = (field: string, v: unknown) => {
    if (v === null || v === undefined) return '—';
    const prefix = field === 'result' ? 'inv' : field === 'status' ? 'status' : field === 'condition' ? 'condition' : field === 'request' ? 'request' : null;
    return prefix ? t(`${prefix}.${v}` as MessageKey) : String(v);
  };
  return (
    <section className="card p-4">
      <h2 className="mb-3 text-sm font-semibold text-navy-900">{t('asset.history')}</h2>
      {events.error ? <ErrorState error={events.error} /> : !events.data ? <Loading /> : (
        <ol className="space-y-4 border-l-2 border-navy-100 pl-4">
          {events.data.map((e) => (
            <li key={e.id} className="text-sm">
              <p className="font-medium text-navy-900">{t(`event.${e.kind}` as MessageKey)}</p>
              <p className="text-xs text-slate-500">{date.format(new Date(e.created_at))} · {e.actor_name ?? '—'}</p>
              {Object.entries(e.changes).map(([field, [from, to]]) => (
                <p key={field} className="text-xs">{FIELD_LABELS[field] ? t(FIELD_LABELS[field]) : field}: {from !== null && <span className="text-slate-500">{value(field, from)} → </span>}<b className="font-medium">{value(field, to)}</b></p>
              ))}
              {e.note && <p className="text-xs text-slate-600 italic">{e.note}</p>}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export function AssetPage() {
  const { id } = useParams();
  const { t } = useI18n();
  const { can } = useAuth();
  const asset = useOrgQuery<Asset>(`/assets/${id}`);
  const [dialog, setDialog] = useState<RequestKind | 'edit' | 'archive' | null>(null);
  const archive = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}/assets/${id}/archive`, 'POST', v), () => setDialog(null));
  if (asset.error) return <ErrorState error={asset.error} />;
  const a = asset.data;
  if (!a || a.id !== id) return <Loading />;

  const open = !a.archived_at && a.status !== 'DISPOSED';
  const pending = a.status === 'TRANSFER_PENDING';
  const actions: RequestKind[] = ['assign', ...(a.employee_id ? ['unassign' as const] : []), 'transfer', 'relocate', 'status', a.decommission_started_at ? 'dispose' : 'decommission'];

  const rows: [string, ReactNode][] = [
    [t('asset.category'), a.category_name],
    [t('asset.manufacturer'), a.manufacturer],
    [t('asset.model'), a.model],
    [t('asset.serial'), a.serial_number],
    [t('asset.department'), a.department_name],
    [t('asset.building'), a.building_name],
    [t('asset.floor'), a.floor],
    [t('asset.room'), a.room_name],
    [t('asset.employee'), a.employee_name],
    [t('asset.condition'), t(`condition.${a.condition}` as MessageKey)],
    [t('asset.acquired'), a.acquisition_date],
    [t('asset.value'), a.acquisition_value && `${Number(a.acquisition_value).toLocaleString('ru-RU')} ${a.currency}`],
    [t('asset.supplier'), a.supplier],
    [t('asset.warranty'), a.warranty_until],
    [t('asset.warrantyNotes'), a.warranty_notes],
    [t('asset.description'), a.description],
    [t('asset.notes'), a.notes],
  ];

  return (
    <>
      <PageHeader title={`${a.name} · ${a.inventory_number}`} action={<span className="flex flex-wrap items-center gap-2">
        <Badge tone={statusTone(a.status)}>{t(`status.${a.status}` as MessageKey)}</Badge>
        {open && can('assets.manage') && <>
          <Button variant="secondary" onClick={() => setDialog('edit')}>{t('common.edit')}</Button>
          <Button variant="secondary" onClick={() => { archive.reset(); setDialog('archive'); }}>{t('asset.archive')}</Button>
        </>}
      </span>} />
      {pending && <p className="mb-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">{t('asset.pending')}</p>}
      {open && can('assets.request') && (
        <section className="card mb-4 p-4">
          <h2 className="mb-2 text-sm font-semibold text-navy-900">{t('asset.actions')}</h2>
          <div className="flex flex-wrap gap-2">{actions.map((k) => <Button key={k} variant="secondary" onClick={() => setDialog(k)}>{t(`request.${k}`)}</Button>)}</div>
        </section>
      )}
      <AssetExtras asset={a} />
      <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-4">
          <section className="card p-4">
            <h2 className="mb-3 text-sm font-semibold text-navy-900">{t('asset.details')}</h2>
            <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
              {rows.map(([label, value]) => <div key={label}><dt className="text-xs text-slate-500">{label}</dt><dd className="text-sm break-words">{value ?? '—'}</dd></div>)}
            </dl>
          </section>
          <Files asset={a} />
        </div>
        <History assetId={a.id} />
      </div>
      {dialog === 'edit' && <AssetForm row={a} close={() => setDialog(null)} />}
      {dialog && dialog !== 'edit' && dialog !== 'archive' && <RequestForm asset={a} kind={dialog} close={() => setDialog(null)} />}
      {dialog === 'archive' && (
        <Modal title={t('asset.archive')} onClose={() => setDialog(null)}>
          <p className="mb-4 text-sm text-slate-600">{t('asset.archiveHint')}</p>
          <AutoForm fields={[{ name: 'reason', label: t('asset.reason'), type: 'textarea', required: true, wide: true }]} busy={archive.isPending} error={archive.error}
            submit={t('asset.archive')} onCancel={() => setDialog(null)} onSubmit={(v) => archive.mutate(v)} />
        </Modal>
      )}
    </>
  );
}
