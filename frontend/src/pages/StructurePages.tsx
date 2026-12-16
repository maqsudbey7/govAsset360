import { zodResolver } from '@hookform/resolvers/zod';
import { Plus } from 'lucide-react';
import { useDeferredValue, useState, type ReactNode } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { api } from '../api/client';
import { Alert, Badge, Button, DataTable, ErrorState, Field, FormActions, Loading, Modal, PageHeader, Pagination, type Column } from '../components/ui';
import { useOptions, useOrgMutation, useOrgQuery } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n } from '../i18n';
import type { Branch, Department, Page } from '../types';
import * as rules from '../utils/forms';

type Unit = { id: string; name: string; code: string; is_active: boolean };

function UnitList<T extends Unit>({ path, title, createLabel, manage, columns, form }: {
  path: '/branches' | '/departments';
  title: string;
  createLabel: string;
  manage: boolean;
  columns: Column<T>[];
  form: (row: T | null, close: () => void) => ReactNode;
}) {
  const { t } = useI18n();
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState('true');
  const [editing, setEditing] = useState<T | 'new' | null>(null);
  const q = useDeferredValue(search);
  const list = useOrgQuery<Page<T>>(path, { q, page, active: status });
  const toggle = useOrgMutation<T>((row, base) => api(`${base}${path}/${row.id}`, 'PATCH', { is_active: !row.is_active }), () => {});

  const all: Column<T>[] = [
    { header: t('common.code'), cell: (r) => <code className="text-xs">{r.code}</code> },
    { header: t('common.name'), cell: (r) => <span className="font-medium">{r.name}</span> },
    ...columns,
    { header: t('common.status'), cell: (r) => <Badge tone={r.is_active ? 'green' : 'slate'}>{t(r.is_active ? 'common.active' : 'common.archived')}</Badge> },
  ];
  if (manage) all.push({
    header: t('common.actions'), className: 'text-right whitespace-nowrap', cell: (r) => <span className="inline-flex gap-3">
      <Button variant="link" onClick={() => setEditing(r)}>{t('common.edit')}</Button>
      <Button variant="link" disabled={toggle.isPending} onClick={() => toggle.mutate(r)}>{t(r.is_active ? 'common.archive' : 'common.restore')}</Button>
    </span>,
  });

  return (
    <>
      <PageHeader title={title} action={manage && <Button onClick={() => setEditing('new')}><Plus className="size-4" />{createLabel}</Button>} />
      <div className="mb-3"><Alert error={toggle.error} /></div>
      <div className="card">
        <div className="flex flex-wrap gap-2 border-b border-slate-200 p-3">
          <input className="input max-w-xs" placeholder={t('common.search')} aria-label={t('common.search')} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          <select className="input w-auto!" aria-label={t('common.status')} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="true">{t('common.active')}</option>
            <option value="false">{t('common.archived')}</option>
            <option value="">{t('common.all')}</option>
          </select>
        </div>
        {list.error ? <ErrorState error={list.error} retry={() => void list.refetch()} /> : !list.data ? <Loading /> : <>
          <DataTable columns={all} rows={list.data.items} />
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>}
      </div>
      {editing && form(editing === 'new' ? null : editing, () => setEditing(null))}
    </>
  );
}

function BranchForm({ row, close }: { row: Branch | null; close: () => void }) {
  const { t } = useI18n();
  const schema = z.object({ name: rules.name, code: rules.code, address: z.string().max(400) });
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(schema), defaultValues: { name: row?.name ?? '', code: row?.code ?? '', address: row?.address ?? '' } });
  const save = useOrgMutation<z.infer<typeof schema>>((v, base) => api(`${base}/branches${row ? `/${row.id}` : ''}`, row ? 'PATCH' : 'POST', { ...v, address: rules.orNull(v.address) }), close);
  return (
    <Modal title={t(row ? 'branches.edit' : 'branches.new')} onClose={close}>
      <form noValidate className="space-y-4" onSubmit={handleSubmit((v) => save.mutate(v))}>
        <Alert error={save.error} />
        <Field label={t('common.name')} error={errors.name?.message}><input className="input" {...register('name')} /></Field>
        <Field label={t('common.code')} error={errors.code?.message}><input className="input" {...register('code')} /></Field>
        <Field label={t('common.address')} error={errors.address?.message}><input className="input" {...register('address')} /></Field>
        <FormActions onCancel={close} busy={save.isPending} />
      </form>
    </Modal>
  );
}

export function BranchesPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  return (
    <UnitList<Branch> path="/branches" title={t('nav.branches')} createLabel={t('branches.new')} manage={can('branches.manage')}
      columns={[{ header: t('common.address'), cell: (r) => r.address ?? '—' }]}
      form={(row, close) => <BranchForm row={row} close={close} />} />
  );
}

function DepartmentFields({ row, departments, branches, close }: { row: Department | null; departments: Department[]; branches: Branch[]; close: () => void }) {
  const { t } = useI18n();
  const { can } = useAuth();
  const schema = z.object({ name: rules.name, code: rules.code, parent_id: z.string(), branch_id: z.string() });
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(schema), defaultValues: { name: row?.name ?? '', code: row?.code ?? '', parent_id: row?.parent_id ?? '', branch_id: row?.branch_id ?? '' } });
  const save = useOrgMutation<z.infer<typeof schema>>((v, base) => {
    const body: Record<string, string | null> = { name: v.name, code: v.code, parent_id: v.parent_id || null };
    // Without branches.read the branch is unknown here, so leave it untouched.
    if (can('branches.read')) body.branch_id = v.branch_id || null;
    return api(`${base}/departments${row ? `/${row.id}` : ''}`, row ? 'PATCH' : 'POST', body);
  }, close);
  return (
    <form noValidate className="space-y-4" onSubmit={handleSubmit((v) => save.mutate(v))}>
      <Alert error={save.error} />
      <Field label={t('common.name')} error={errors.name?.message}><input className="input" {...register('name')} /></Field>
      <Field label={t('common.code')} error={errors.code?.message}><input className="input" {...register('code')} /></Field>
      <Field label={t('departments.parent')}>
        <select className="input" {...register('parent_id')}>
          <option value="">{t('common.none')}</option>
          {departments.filter((d) => (d.is_active || d.id === row?.parent_id) && d.id !== row?.id).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      </Field>
      {can('branches.read') && (
        <Field label={t('departments.branch')}>
          <select className="input" {...register('branch_id')}>
            <option value="">{t('common.none')}</option>
            {branches.filter((b) => b.is_active || b.id === row?.branch_id).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
        </Field>
      )}
      <FormActions onCancel={close} busy={save.isPending} />
    </form>
  );
}

function DepartmentForm({ row, close }: { row: Department | null; close: () => void }) {
  const { t } = useI18n();
  const { can } = useAuth();
  const departments = useOrgQuery<Page<Department>>('/departments', { page_size: 200 });
  const branches = useOrgQuery<Page<Branch>>('/branches', { page_size: 200 }, can('branches.read'));
  // Mount the form only once options exist, so the selects show the saved values.
  const ready = departments.data && (branches.data || !can('branches.read'));
  return (
    <Modal title={t(row ? 'departments.edit' : 'departments.new')} onClose={close}>
      {ready ? <DepartmentFields row={row} departments={departments.data!.items} branches={branches.data?.items ?? []} close={close} /> : <Loading />}
    </Modal>
  );
}

export function DepartmentsPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const departments = useOptions<Department>('/departments', true);
  const branches = useOptions<Branch>('/branches', can('branches.read'));
  const nameOf = (items: Unit[], id: string | null) => items.find((i) => i.id === id)?.name ?? '—';
  return (
    <UnitList<Department> path="/departments" title={t('nav.departments')} createLabel={t('departments.new')} manage={can('departments.manage')}
      columns={[
        { header: t('departments.parent'), cell: (r) => nameOf(departments, r.parent_id) },
        { header: t('departments.branch'), cell: (r) => nameOf(branches, r.branch_id) },
      ]}
      form={(row, close) => <DepartmentForm row={row} close={close} />} />
  );
}
