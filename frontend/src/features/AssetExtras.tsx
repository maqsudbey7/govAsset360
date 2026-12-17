import { Printer, Wrench } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { api, blob, query } from '../api/client';
import { AutoForm } from '../components/AutoForm';
import { Button, Modal } from '../components/ui';
import { useAuth } from '../hooks/useAuth';
import { useI18n, type MessageKey } from '../i18n';
import { FaultForm } from '../pages/WorkPages';
import type { Asset, Page } from '../types';
import { useOrgMutation, useOrgQuery, useOrgUrl } from './useOrgData';

export interface Label { id: string; name: string; inventory_number: string; svg: string }

/** Printable sheet of QR labels; the SVG comes from our own API and contains only paths. */
export function Labels({ ids, close }: { ids: string[]; close: () => void }) {
  const { t } = useI18n();
  const labels = useOrgQuery<Label[]>('/labels', { ids: ids.join(',') });
  return (
    <div className="fixed inset-0 z-50 overflow-auto bg-white p-4">
      <div className="no-print mb-4 flex justify-end gap-2">
        <Button onClick={() => window.print()}><Printer className="size-4" />{t('ux.print')}</Button>
        <Button variant="secondary" onClick={close}>{t('common.close')}</Button>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 print:grid-cols-3">
        {labels.data?.map((l) => (
          <figure key={l.id} className="flex break-inside-avoid flex-col items-center border border-dashed border-slate-400 p-3 text-center">
            <img alt={l.inventory_number} className="size-32" src={`data:image/svg+xml;utf8,${encodeURIComponent(l.svg.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" '))}`} />
            <figcaption className="mt-1 text-xs"><b className="block">{l.inventory_number}</b>{l.name}</figcaption>
          </figure>
        ))}
      </div>
    </div>
  );
}

interface Valuation { currency: string; base_value: string | null; current_value: string | null; method: string | null; history: { id: string; on_date: string; value: string; reason: string }[] }

export function AssetExtras({ asset }: { asset: Asset }) {
  const { t } = useI18n();
  const { can } = useAuth();
  const base = useOrgUrl();
  const [qr, setQr] = useState<string>();
  const [dialog, setDialog] = useState<'fault' | 'label' | 'value' | null>(null);
  const valuation = useOrgQuery<Valuation>(`/assets/${asset.id}/valuation`, {}, can('valuation.read'));
  const work = useOrgQuery<Page<{ id: string; title: string; status: string }>>('/maintenance', { asset_id: asset.id, page_size: 5 }, can('maintenance.read'));
  const revalue = useOrgMutation<Record<string, unknown>>((v, url) => api(`${url}/assets/${asset.id}/valuation`, 'POST', v), () => setDialog(null));
  useEffect(() => {
    let url: string | undefined;
    let cancelled = false;
    blob(query(`${base}/assets/${asset.id}/qr`, {})).then((b) => { if (!cancelled) setQr((url = URL.createObjectURL(b))); }).catch(() => undefined);
    return () => { cancelled = true; if (url) URL.revokeObjectURL(url); };
  }, [base, asset.id]);
  const money = (v: string | null) => (v === null ? '—' : `${Number(v).toLocaleString('ru-RU')} ${valuation.data?.currency}`);
  return (
    <div className="mb-4 grid gap-4 md:grid-cols-3">
      <section className="card flex items-center gap-4 p-4">
        {qr ? <img src={qr} alt="QR" className="size-28" /> : <div className="size-28 animate-pulse rounded-xl bg-slate-100" />}
        <Button variant="secondary" onClick={() => setDialog('label')}><Printer className="size-4" />{t('ux.printLabels')}</Button>
      </section>
      {can('maintenance.read') && (
        <section className="card p-4">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-navy-900">{t('nav.maintenance')}</h2>
            {can('maintenance.report') && !asset.archived_at && <Button variant="secondary" onClick={() => setDialog('fault')}><Wrench className="size-4" />{t('ux.reportFault')}</Button>}
          </div>
          <ul className="text-sm">{work.data?.items.map((w) => <li key={w.id}><Link className="text-navy-700 hover:underline" to={`/maintenance/${w.id}`}>{w.title}</Link> <span className="text-xs text-slate-500">{t(`mnt.${w.status}` as MessageKey)}</span></li>)}</ul>
          {!work.data?.items.length && <p className="text-sm text-slate-500">—</p>}
        </section>
      )}
      {valuation.data && (
        <section className="card p-4">
          <h2 className="text-sm font-semibold text-navy-900">{t('fin.valuation')}</h2>
          <p className="text-xs text-slate-500">{t('fin.base')}: {money(valuation.data.base_value)}</p>
          <p className="text-xl font-bold text-navy-900">{money(valuation.data.current_value)}</p>
          <p className="text-xs text-slate-500">{valuation.data.method ? t(`fin.${valuation.data.method}` as MessageKey) : t('fin.noRule')}</p>
          {can('valuation.manage') && <Button variant="link" onClick={() => { revalue.reset(); setDialog('value'); }}>{t('fin.revalue')}</Button>}
        </section>
      )}
      {dialog === 'fault' && <FaultForm assetId={asset.id} close={() => setDialog(null)} />}
      {dialog === 'label' && <Labels ids={[asset.id]} close={() => setDialog(null)} />}
      {dialog === 'value' && (
        <Modal title={t('fin.revalue')} onClose={() => setDialog(null)}>
          <AutoForm busy={revalue.isPending} error={revalue.error} onCancel={() => setDialog(null)} onSubmit={(v) => revalue.mutate(v)} fields={[
            { name: 'on_date', label: t('ux.date'), type: 'date', required: true },
            { name: 'value', label: t('fin.value'), type: 'number', required: true },
            { name: 'reason', label: t('fin.reason'), type: 'textarea', required: true, wide: true },
          ]} />
        </Modal>
      )}
    </div>
  );
}
