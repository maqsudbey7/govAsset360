import { Plus } from 'lucide-react';
import { useDeferredValue, useState } from 'react';
import { api } from '../api/client';
import { AutoForm, nullable, type FieldSpec } from '../components/AutoForm';
import { Alert, Badge, Button, DataTable, ErrorState, Loading, Modal, PageHeader, Pagination, type Column } from '../components/ui';
import { toOptions } from '../features/assetForms';
import { useOptions, useOrgMutation, useOrgQuery } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n } from '../i18n';
import type { Building, Category, Department, Employee, Page, Room } from '../types';

type Row = { id: string; is_active: boolean };

function Registry<T extends Row>({ path, title, createLabel, editLabel, manage, columns, fields, editFields }: {
  path: string;
  title: string;
  createLabel: string;
  editLabel: string;
  manage: boolean;
  columns: Column<T>[];
  fields: FieldSpec[];
  editFields?: FieldSpec[];
}) {
  const { t } = useI18n();
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<T | 'new' | null>(null);
  const q = useDeferredValue(search);
  const list = useOrgQuery<Page<T>>(path, { q, page });
  const row = editing === 'new' ? null : editing;
  const save = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}${path}${row ? `/${row.id}` : ''}`, row ? 'PATCH' : 'POST', v), () => setEditing(null));
  const toggle = useOrgMutation<T>((r, base) => api(`${base}${path}/${r.id}`, 'PATCH', { is_active: !r.is_active }), () => {});
  const shown = row ? editFields ?? fields : fields;

  const all: Column<T>[] = [...columns, { header: t('common.status'), cell: (r) => <Badge tone={r.is_active ? 'green' : 'slate'}>{t(r.is_active ? 'common.active' : 'common.archived')}</Badge> }];
  if (manage) all.push({
    header: t('common.actions'), className: 'text-right whitespace-nowrap', cell: (r) => <span className="inline-flex gap-3">
      <Button variant="link" onClick={() => { save.reset(); setEditing(r); }}>{t('common.edit')}</Button>
      <Button variant="link" disabled={toggle.isPending} onClick={() => toggle.mutate(r)}>{t(r.is_active ? 'common.archive' : 'common.restore')}</Button>
    </span>,
  });

  return (
    <>
      <PageHeader title={title} action={manage && <Button onClick={() => { save.reset(); setEditing('new'); }}><Plus className="size-4" />{createLabel}</Button>} />
      <div className="mb-3"><Alert error={toggle.error} /></div>
      <div className="card">
        <div className="border-b border-slate-200 p-3"><input className="input max-w-xs" placeholder={t('common.search')} aria-label={t('common.search')} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} /></div>
        {list.error ? <ErrorState error={list.error} retry={() => void list.refetch()} /> : !list.data ? <Loading /> : <>
          <DataTable columns={all} rows={list.data.items} />
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>}
      </div>
      {editing && (
        <Modal title={row ? editLabel : createLabel} onClose={() => setEditing(null)}>
          <AutoForm fields={shown} initial={Object.fromEntries(shown.map((f) => [f.name, String(row?.[f.name as keyof T] ?? '')]))}
            busy={save.isPending} error={save.error} onCancel={() => setEditing(null)} onSubmit={(v) => save.mutate(nullable(v))} />
        </Modal>
      )}
    </>
  );
}

export function EmployeesPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const departments = useOptions<Department>('/departments', true);
  return (
    <Registry<Employee> path="/employees" title={t('nav.employees')} createLabel={t('registry.newEmployee')} editLabel={t('registry.editEmployee')} manage={can('employees.manage')}
      columns={[
        { header: t('registry.personnelNumber'), cell: (e) => <code className="text-xs">{e.code}</code> },
        { header: t('users.fullName'), cell: (e) => <span className="font-medium">{e.name}</span> },
        { header: t('registry.position'), cell: (e) => e.position ?? '—' },
        { header: t('users.department'), cell: (e) => departments.find((d) => d.id === e.department_id)?.name ?? '—' },
      ]}
      fields={[
        { name: 'code', label: t('registry.personnelNumber'), required: true },
        { name: 'name', label: t('users.fullName'), required: true },
        { name: 'position', label: t('registry.position') },
        { name: 'department_id', label: t('users.department'), type: 'select', options: toOptions(departments) },
      ]} />
  );
}

export function CategoriesPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  return (
    <Registry<Category> path="/categories" title={t('nav.categories')} createLabel={t('registry.newCategory')} editLabel={t('registry.editCategory')} manage={can('categories.manage')}
      columns={[
        { header: t('common.code'), cell: (c) => <code className="text-xs">{c.code}</code> },
        { header: t('common.name'), cell: (c) => <span className="font-medium">{c.name}</span> },
      ]}
      fields={[{ name: 'name', label: t('common.name'), required: true }, { name: 'code', label: t('common.code'), required: true }]} />
  );
}

export function LocationsPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const [tab, setTab] = useState<'buildings' | 'rooms'>('buildings');
  const buildings = useOptions<Building>('/buildings', true);
  const manage = can('locations.manage');
  const common: FieldSpec[] = [{ name: 'name', label: t('common.name'), required: true }, { name: 'code', label: t('common.code'), required: true }];
  const room: FieldSpec[] = [
    { name: 'code', label: t('registry.roomNumber'), required: true },
    { name: 'name', label: t('common.name'), required: true },
    { name: 'floor', label: t('registry.floor'), type: 'number', required: true },
    { name: 'area', label: t('fac.area'), type: 'number' },
    { name: 'room_type', label: t('fac.roomType') },
  ];
  return (
    <>
      <div className="mb-4 flex gap-2">
        {(['buildings', 'rooms'] as const).map((k) => <Button key={k} variant={tab === k ? 'primary' : 'secondary'} onClick={() => setTab(k)}>{t(`registry.${k}`)}</Button>)}
      </div>
      {tab === 'buildings' ? (
        <Registry<Building> key="b" path="/buildings" title={t('registry.buildings')} createLabel={t('registry.newBuilding')} editLabel={t('registry.editBuilding')} manage={manage}
          columns={[
            { header: t('common.code'), cell: (b) => <code className="text-xs">{b.code}</code> },
            { header: t('common.name'), cell: (b) => <span className="font-medium">{b.name}</span> },
            { header: t('common.address'), cell: (b) => b.address ?? '—' },
          ]}
          fields={[...common, { name: 'address', label: t('common.address'), wide: true }, { name: 'total_area', label: t('fac.area'), type: 'number' }, { name: 'latitude', label: t('fac.lat'), type: 'number' }, { name: 'longitude', label: t('fac.lon'), type: 'number' }]} />
      ) : (
        <Registry<Room> key="r" path="/rooms" title={t('registry.rooms')} createLabel={t('registry.newRoom')} editLabel={t('registry.editRoom')} manage={manage}
          columns={[
            { header: t('registry.roomNumber'), cell: (r) => <code className="text-xs">{r.code}</code> },
            { header: t('common.name'), cell: (r) => <span className="font-medium">{r.name}</span> },
            { header: t('registry.building'), cell: (r) => buildings.find((b) => b.id === r.building_id)?.name ?? '—' },
            { header: t('registry.floor'), cell: (r) => r.floor },
          ]}
          fields={[{ name: 'building_id', label: t('registry.building'), type: 'select', required: true, options: toOptions(buildings.filter((b) => b.is_active)) }, ...room]}
          editFields={room} />
      )}
    </>
  );
}
