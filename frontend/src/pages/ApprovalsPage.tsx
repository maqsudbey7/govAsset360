import { useState } from 'react';
import { Link } from 'react-router';
import { api } from '../api/client';
import { AutoForm, nullable } from '../components/AutoForm';
import { Alert, Badge, Button, DataTable, ErrorState, Loading, Modal, PageHeader, Pagination, type Column } from '../components/ui';
import { useOrgMutation, useOrgQuery } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n } from '../i18n';
import type { AssetRequest, Page } from '../types';

export function ApprovalsPage() {
  const { t, locale } = useI18n();
  const { me, can } = useAuth();
  const [status, setStatus] = useState('PENDING');
  const [page, setPage] = useState(1);
  const [deciding, setDeciding] = useState<{ row: AssetRequest; approve: boolean } | null>(null);
  const list = useOrgQuery<Page<AssetRequest>>('/requests', { status, page });
  const decide = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}/requests/${deciding!.row.id}/decision`, 'POST', { approve: deciding!.approve, ...v }), () => setDeciding(null));
  const cancel = useOrgMutation<AssetRequest>((r, base) => api(`${base}/requests/${r.id}/cancel`, 'POST'), () => {});
  const target = (r: AssetRequest) => r.kind === 'status' && r.target ? t(`status.${r.target}` as 'status.ACTIVE') : r.target ?? '—';
  const date = new Intl.DateTimeFormat(locale === 'en' ? 'en-GB' : locale === 'ru' ? 'ru-RU' : 'uz-UZ', { dateStyle: 'short', timeStyle: 'short' });

  const columns: Column<AssetRequest>[] = [
    { header: t('request.asset'), cell: (r) => <><Link className="font-medium text-navy-700 hover:underline" to={`/assets/${r.asset_id}`}>{r.asset_name}</Link><code className="block text-xs text-slate-500">{r.inventory_number}</code></> },
    { header: t('request.kind'), cell: (r) => t(`request.${r.kind}` as 'request.assign') },
    { header: t('request.target'), cell: target },
    { header: t('asset.reason'), cell: (r) => <span className="block max-w-56">{r.reason}</span> },
    { header: t('request.by'), cell: (r) => <>{r.requested_by_name}<span className="block text-xs text-slate-500">{date.format(new Date(r.created_at))}</span></> },
    { header: t('common.status'), cell: (r) => <><Badge tone={r.status === 'APPROVED' ? 'green' : r.status === 'PENDING' ? 'amber' : 'slate'}>{t(`request.${r.status}` as 'request.PENDING')}</Badge>{r.decided_by_name && <span className="block text-xs text-slate-500">{r.decided_by_name}</span>}</> },
    {
      header: t('common.actions'), className: 'text-right whitespace-nowrap', cell: (r) => {
        if (r.status !== 'PENDING') return '—';
        // Mirrors the server rule: nobody decides their own request.
        if (r.requested_by === me?.id) return can('assets.request') ? <Button variant="link" onClick={() => cancel.mutate(r)}>{t('request.cancel')}</Button> : '—';
        return can('assets.approve') ? <span className="inline-flex gap-3">
          <Button variant="link" onClick={() => { decide.reset(); setDeciding({ row: r, approve: true }); }}>{t('request.approve')}</Button>
          <Button variant="link" className="text-red-700!" onClick={() => { decide.reset(); setDeciding({ row: r, approve: false }); }}>{t('request.reject')}</Button>
        </span> : '—';
      },
    },
  ];

  return (
    <>
      <PageHeader about={t('about.approvals')} title={t('nav.approvals')} />
      <div className="mb-3"><Alert error={cancel.error} /></div>
      <div className="card">
        <div className="border-b border-slate-200 p-3">
          <select className="input w-auto!" aria-label={t('common.status')} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            {(['PENDING', 'APPROVED', 'REJECTED', 'CANCELLED'] as const).map((s) => <option key={s} value={s}>{t(`request.${s}`)}</option>)}
            <option value="">{t('common.all')}</option>
          </select>
        </div>
        {list.error ? <ErrorState error={list.error} retry={() => void list.refetch()} /> : !list.data ? <Loading /> : <>
          <DataTable columns={columns} rows={list.data.items} />
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>}
      </div>
      {deciding && (
        <Modal title={`${t(deciding.approve ? 'request.approve' : 'request.reject')}: ${deciding.row.asset_name}`} onClose={() => setDeciding(null)}>
          <p className="mb-4 text-sm">{t(`request.${deciding.row.kind}` as 'request.assign')} → <b>{target(deciding.row)}</b></p>
          <AutoForm fields={[{ name: 'note', label: t('request.note'), type: 'textarea', wide: true }]} busy={decide.isPending} error={decide.error}
            submit={t(deciding.approve ? 'request.approve' : 'request.reject')} onCancel={() => setDeciding(null)} onSubmit={(v) => decide.mutate(nullable(v))} />
        </Modal>
      )}
    </>
  );
}
