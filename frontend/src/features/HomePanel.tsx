import { BadgeCheck, ChevronRight, PackagePlus, QrCode, Search, Wrench } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { useAuth } from '../hooks/useAuth';
import { useI18n, type MessageKey } from '../i18n';
import { FaultForm } from '../pages/WorkPages';
import { AssetForm } from './assetForms';
import { useOrgQuery } from './useOrgData';

/** The top of the home page: what needs this person, and the most common actions. */
export function HomePanel() {
  const { t } = useI18n();
  const { me, can } = useAuth();
  const [dialog, setDialog] = useState<'asset' | 'fault' | null>(null);
  const tasks = useOrgQuery<{ kind: string; count: number; link: string }[]>('/tasks');
  const icon = 'flex size-11 shrink-0 items-center justify-center rounded-2xl';
  return (
    <div className="mb-6 space-y-5">
      <div className="rounded-3xl bg-gradient-to-br from-navy-600 via-navy-700 to-navy-900 p-6 text-white shadow-lg shadow-navy-800/20">
        <h1 className="text-2xl font-bold tracking-tight">{t('ux.hello', { name: me?.full_name ?? '' })}</h1>
        <p className="mt-1 text-sm text-navy-100">{t('app.tagline')}</p>
      </div>
      <section>
        <h2 className="mb-2 text-sm font-semibold text-navy-900">{t('ux.quick')}</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {can('assets.manage') && <button type="button" className="tile" onClick={() => setDialog('asset')}><span className={`${icon} bg-navy-100 text-navy-700`}><PackagePlus className="size-5" /></span><b className="text-sm">{t('ux.addAsset')}</b></button>}
          {can('maintenance.report') && <button type="button" className="tile" onClick={() => setDialog('fault')}><span className={`${icon} bg-amber-100 text-amber-800`}><Wrench className="size-5" /></span><b className="text-sm">{t('ux.reportFault')}</b></button>}
          {can('assets.read') && <Link className="tile" to="/scan"><span className={`${icon} bg-emerald-100 text-emerald-800`}><QrCode className="size-5" /></span><b className="text-sm">{t('ux.scanQr')}</b></Link>}
          {can('assets.read') && <Link className="tile" to="/assets"><span className={`${icon} bg-violet-100 text-violet-800`}><Search className="size-5" /></span><b className="text-sm">{t('ux.findAsset')}</b></Link>}
        </div>
      </section>
      {tasks.data && (
        <section>
          <h2 className="mb-2 text-sm font-semibold text-navy-900">{t('ux.todo')}</h2>
          {!tasks.data.length ? <p className="card flex items-center gap-3 p-4 text-sm text-slate-600"><BadgeCheck className="size-5 text-emerald-600" />{t('ux.nothing')}</p> : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {tasks.data.map((task) => <Link key={task.kind} to={task.link} className="tile">
                <span className={`${icon} bg-red-50 text-lg font-bold text-red-700`}>{task.count}</span>
                <span className="flex-1 text-sm font-medium">{t(`tasks.${task.kind}` as MessageKey)}</span>
                <ChevronRight className="size-4 text-slate-400" />
              </Link>)}
            </div>
          )}
        </section>
      )}
      {dialog === 'asset' && <AssetForm row={null} close={() => setDialog(null)} />}
      {dialog === 'fault' && <FaultForm close={() => setDialog(null)} />}
    </div>
  );
}
