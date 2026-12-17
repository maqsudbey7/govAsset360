import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Banknote, Boxes, Clock, ShieldAlert, GitBranch, Network, UserMinus, UserRoundX, Users, type LucideIcon } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useState } from 'react';
import { api, query } from '../api/client';
import { Empty, ErrorState, Loading } from '../components/ui';
import { HomePanel } from '../features/HomePanel';
import { useOptions } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n, type MessageKey } from '../i18n';
import { roleName } from '../layouts/AppLayout';
import type { CountItem, Dashboard, Department, OperationStats } from '../types';

function Stat({ label, value, icon: Icon }: { label: string; value: number; icon: LucideIcon }) {
  return (
    <div className="card p-4">
      <div className="flex items-start justify-between gap-2"><span className="text-sm text-slate-500">{label}</span><Icon className="size-4 text-navy-500" /></div>
      <p className="mt-2 text-3xl font-semibold text-navy-900 tabular-nums">{value}</p>
    </div>
  );
}

function CountChart({ title, data }: { title: string; data: CountItem[] }) {
  return (
    <section className="card p-4">
      <h2 className="mb-3 text-sm font-semibold text-navy-900">{title}</h2>
      {data.length ? (
        <ResponsiveContainer width="100%" height={Math.max(180, data.length * 34)}>
          <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16 }}>
            <CartesianGrid horizontal={false} stroke="#e2e8f0" />
            <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
            <YAxis type="category" dataKey="label" width={170} tick={{ fontSize: 11 }} interval={0} />
            <Tooltip cursor={{ fill: '#f1f5fb' }} />
            <Bar dataKey="count" name={title} fill="#2f62dc" radius={[0, 4, 4, 0]} barSize={16} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      ) : <Empty />}
    </section>
  );
}

function OperationTiles({ stats }: { stats: OperationStats }) {
  const { t } = useI18n();
  const tiles: [MessageKey, string | number | null][] = [
    ['stats.openWork', stats.open_maintenance],
    ['stats.overdue', stats.overdue_maintenance],
    ['stats.utilization', stats.utilization_percent === null ? null : `${stats.utilization_percent}%`],
    ['stats.notVerified', stats.not_verified],
    ['stats.completion', stats.inventory_completion_percent === null ? null : `${stats.inventory_completion_percent}%`],
    ['stats.spent', stats.expenses?.map((e) => `${Number(e.total).toLocaleString('ru-RU')} ${e.currency}`).join(', ') || null],
  ];
  return (
    <div className="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-6">
      {tiles.filter(([, v]) => v !== null).map(([label, value]) => (
        <div key={label} className="card p-4"><p className="text-xs text-slate-500">{t(label)}</p><p className="mt-1 text-lg font-bold break-words text-navy-900">{value}</p></div>
      ))}
    </div>
  );
}

function AssetSection() {
  const { t } = useI18n();
  const { organization, can } = useAuth();
  const [filters, setFilters] = useState({ department_id: '', acquired_from: '', acquired_to: '' });
  const id = organization?.organization_id;
  const departments = useOptions<Department>('/departments', can('departments.read'));
  const { data } = useQuery({
    queryKey: ['dashboard', id, filters],
    queryFn: () => api<Dashboard>(query(`/organizations/${id}/dashboard`, filters)),
    placeholderData: keepPreviousData,
  });
  const stats = data?.assets;
  if (!stats) return null;
  const set = (patch: Partial<typeof filters>) => setFilters({ ...filters, ...patch });
  const labelled = (items: CountItem[], prefix: 'status' | 'condition') => items.map((i) => ({ ...i, label: t(`${prefix}.${i.key}` as 'status.ACTIVE') }));
  return (
    <>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <select className="input w-auto!" aria-label={t('asset.department')} value={filters.department_id} onChange={(e) => set({ department_id: e.target.value })}>
          <option value="">{t('stats.allDepartments')}</option>
          {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        {(['acquired_from', 'acquired_to'] as const).map((key) => (
          <label key={key} className="text-xs text-slate-500">{t(key === 'acquired_from' ? 'stats.from' : 'stats.to')}
            <input type="date" className="input block" value={filters[key]} onChange={(e) => set({ [key]: e.target.value })} />
          </label>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label={t('stats.total')} value={stats.total} icon={Boxes} />
        <div className="card p-4">
          <div className="flex items-start justify-between gap-2"><span className="text-sm text-slate-500">{t('stats.value')}</span><Banknote className="size-4 text-navy-500" /></div>
          {stats.values.length ? stats.values.map((v) => <p key={v.currency} className="mt-2 text-lg font-semibold break-words text-navy-900 tabular-nums">{Number(v.total).toLocaleString('ru-RU')} <span className="text-xs text-slate-500">{v.currency}</span></p>) : <p className="mt-2 text-3xl">—</p>}
        </div>
        <Stat label={t('stats.noResponsible')} value={stats.without_responsible} icon={UserMinus} />
        <Stat label={t('stats.warranty')} value={stats.warranty_expiring} icon={ShieldAlert} />
        <Stat label={t('stats.pending')} value={stats.pending_requests} icon={Clock} />
      </div>
      {data && <OperationTiles stats={data.operations} />}
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <CountChart title={t('stats.byCategory')} data={stats.by_category} />
        <CountChart title={t('stats.byStatus')} data={labelled(stats.by_status, 'status')} />
        <CountChart title={t('stats.byDepartment')} data={stats.by_department} />
        <CountChart title={t('stats.byBuilding')} data={stats.by_building} />
        <CountChart title={t('stats.byCondition')} data={labelled(stats.by_condition, 'condition')} />
      </div>
    </>
  );
}

export function DashboardPage() {
  const { t } = useI18n();
  const { organization } = useAuth();
  const id = organization?.organization_id;
  const { data, error, refetch } = useQuery({ queryKey: ['dashboard', id], queryFn: () => api<Dashboard>(`/organizations/${id}/dashboard`), enabled: !!id });
  if (!id) return <Empty />;
  if (error) return <ErrorState error={error} retry={() => void refetch()} />;
  if (!data) return <Loading />;
  return (
    <>
      <HomePanel />
      <AssetSection />
      <h2 className="mt-8 mb-3 text-sm font-semibold text-navy-900">{t('stats.organization')}</h2>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label={t('dashboard.departments')} value={data.departments} icon={Network} />
        <Stat label={t('dashboard.branches')} value={data.branches} icon={GitBranch} />
        <Stat label={t('dashboard.activeMembers')} value={data.active_members} icon={Users} />
        <Stat label={t('dashboard.inactiveMembers')} value={data.inactive_members} icon={UserRoundX} />
        <Stat label={t('dashboard.noDepartment')} value={data.members_without_department} icon={UserMinus} />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <CountChart title={t('dashboard.byRole')} data={data.members_by_role.map((r) => ({ ...r, label: roleName(t, r.key, r.label) }))} />
        <CountChart title={t('dashboard.byDepartment')} data={data.members_by_department} />
      </div>
    </>
  );
}
