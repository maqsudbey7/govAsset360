import { useState } from 'react';
import { api, download } from '../api/client';
import { Alert, Button } from '../components/ui';
import { useI18n } from '../i18n';
import { useOrgMutation, useOrgQuery, useOrgUrl } from './useOrgData';

interface Attachment { id: string; filename: string; label: string | null }

export function Attachments({ kind, id, manage, labels }: { kind: 'building' | 'contract' | 'maintenance'; id: string; manage: boolean; labels?: boolean }) {
  const { t } = useI18n();
  const base = useOrgUrl();
  const [label, setLabel] = useState('before');
  const list = useOrgQuery<Attachment[]>(`/attachments/${kind}/${id}`);
  const upload = useOrgMutation<File>((file) => {
    const form = new FormData();
    form.append('file', file);
    return api(`${base}/attachments/${kind}/${id}${labels ? `?label=${label}` : ''}`, 'POST', form);
  }, () => {});
  return (
    <section className="card p-5">
      <h2 className="mb-2 font-semibold text-navy-900">{t('ux.photos')}</h2>
      {manage && (
        <div className="mb-2 flex flex-wrap gap-2">
          {labels && <select className="input w-auto!" aria-label={t('common.status')} value={label} onChange={(e) => setLabel(e.target.value)}><option value="before">{t('ux.before')}</option><option value="after">{t('ux.after')}</option></select>}
          <input type="file" aria-label={t('asset.upload')} accept="image/jpeg,image/png,image/webp,application/pdf" className="input flex-1" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ''; }} />
        </div>
      )}
      <Alert error={upload.error} />
      <ul className="text-sm">
        {list.data?.map((a) => <li key={a.id} className="flex items-center gap-2">
          {a.label && <span className="text-xs text-slate-500">{t(a.label === 'after' ? 'ux.after' : 'ux.before')}:</span>}
          <Button variant="link" onClick={() => void download(`${base}/attachments/${kind}/${id}/${a.id}`, a.filename)}>{a.filename}</Button>
        </li>)}
      </ul>
    </section>
  );
}
