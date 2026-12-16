import { zodResolver } from '@hookform/resolvers/zod';
import { useQuery } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useDeferredValue, useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { api } from '../api/client';
import { Alert, Badge, Button, DataTable, ErrorState, Field, FormActions, Loading, Modal, PageHeader, Pagination, type Column } from '../components/ui';
import { useOptions, useOrgMutation, useOrgQuery } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { useI18n, type MessageKey } from '../i18n';
import { roleName } from '../layouts/AppLayout';
import type { Department, Member, Page, Role } from '../types';
import * as rules from '../utils/forms';

/** Mirrors the server rule so the UI only offers what will be accepted. */
function useHolds() {
  const { can } = useAuth();
  return (permissions: string[]) => permissions.every(can);
}

function MemberForm({ row, roles, departments, close }: { row: Member | null; roles: Role[]; departments: Department[]; close: () => void }) {
  const { t } = useI18n();
  const holds = useHolds();
  const schema = z.object({
    email: row ? z.string() : rules.email,
    full_name: row ? z.string() : rules.name,
    password: row ? z.string() : rules.newPassword,
    role_id: rules.required,
    department_id: z.string(),
    is_active: z.boolean(),
  });
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(schema), defaultValues: { email: row?.email ?? '', full_name: row?.full_name ?? '', password: '', role_id: row?.role_id ?? '', department_id: row?.department_id ?? '', is_active: row?.is_active ?? true } });
  const save = useOrgMutation<z.infer<typeof schema>>((v, base) => {
    const department_id = v.department_id || null;
    return row
      ? api(`${base}/members/${row.id}`, 'PATCH', { role_id: v.role_id, department_id, is_active: v.is_active })
      : api(`${base}/members`, 'POST', { email: v.email, full_name: v.full_name, password: v.password, role_id: v.role_id, department_id });
  }, close);
  return (
    <Modal title={t(row ? 'users.edit' : 'users.new')} onClose={close}>
      <form noValidate className="space-y-4" onSubmit={handleSubmit((v) => save.mutate(v))}>
        <Alert error={save.error} />
        {row ? <p className="text-sm"><b>{row.full_name}</b><br /><span className="text-slate-500">{row.email}</span></p> : <>
          <Field label={t('users.fullName')} error={errors.full_name?.message}><input className="input" {...register('full_name')} /></Field>
          <Field label={t('auth.email')} error={errors.email?.message}><input type="email" className="input" autoComplete="off" {...register('email')} /></Field>
          <Field label={t('users.tempPassword')} hint={t('auth.passwordRule')} error={errors.password?.message}><input type="password" className="input" autoComplete="new-password" {...register('password')} /></Field>
        </>}
        <Field label={t('users.role')} error={errors.role_id?.message}>
          <select className="input" {...register('role_id')}>
            <option value="">{t('common.none')}</option>
            {roles.filter((r) => holds(r.permissions)).map((r) => <option key={r.id} value={r.id}>{roleName(t, r.code, r.name)}</option>)}
          </select>
        </Field>
        <Field label={t('users.department')}>
          <select className="input" {...register('department_id')}>
            <option value="">{t('common.none')}</option>
            {departments.filter((d) => d.is_active || d.id === row?.department_id).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </Field>
        {row && <label className="flex items-center gap-2 text-sm"><input type="checkbox" {...register('is_active')} />{t('users.activeFlag')}</label>}
        <FormActions onCancel={close} busy={save.isPending} />
      </form>
    </Modal>
  );
}

export function UsersPage() {
  const { t } = useI18n();
  const { me, can } = useAuth();
  const holds = useHolds();
  const [search, setSearch] = useState('');
  const [roleId, setRoleId] = useState('');
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Member | 'new' | null>(null);
  const q = useDeferredValue(search);
  const list = useOrgQuery<Page<Member>>('/members', { q, page, role_id: roleId });
  const roles = useOrgQuery<Role[]>('/roles', {}, can('roles.read')).data ?? [];
  const departments = useOptions<Department>('/departments', can('departments.read'));
  const manage = can('users.manage') && can('roles.read') && can('departments.read');

  const columns: Column<Member>[] = [
    { header: t('users.fullName'), cell: (m) => <><span className="font-medium">{m.full_name}</span><span className="block text-xs text-slate-500">{m.email}</span></> },
    { header: t('users.role'), cell: (m) => <Badge tone="navy">{roleName(t, m.role_code, m.role_name)}</Badge> },
    { header: t('users.department'), cell: (m) => departments.find((d) => d.id === m.department_id)?.name ?? '—' },
    { header: t('common.status'), cell: (m) => <Badge tone={m.is_active ? 'green' : 'slate'}>{t(m.is_active ? 'common.active' : 'common.inactive')}</Badge> },
  ];
  if (manage) columns.push({
    header: t('common.actions'), className: 'text-right', cell: (m) => {
      const role = roles.find((r) => r.id === m.role_id);
      return m.user_id !== me?.id && role && holds(role.permissions) ? <Button variant="link" onClick={() => setEditing(m)}>{t('common.edit')}</Button> : '—';
    },
  });

  return (
    <>
      <PageHeader title={t('nav.users')} action={manage && <Button onClick={() => setEditing('new')}><Plus className="size-4" />{t('users.new')}</Button>} />
      <div className="card">
        <div className="flex flex-wrap gap-2 border-b border-slate-200 p-3">
          <input className="input max-w-xs" placeholder={t('common.search')} aria-label={t('common.search')} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          {can('roles.read') && (
            <select className="input w-auto!" aria-label={t('users.role')} value={roleId} onChange={(e) => { setRoleId(e.target.value); setPage(1); }}>
              <option value="">{t('users.allRoles')}</option>
              {roles.map((r) => <option key={r.id} value={r.id}>{roleName(t, r.code, r.name)}</option>)}
            </select>
          )}
        </div>
        {list.error ? <ErrorState error={list.error} retry={() => void list.refetch()} /> : !list.data ? <Loading /> : <>
          <DataTable columns={columns} rows={list.data.items} />
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={setPage} />
        </>}
      </div>
      {editing && <MemberForm row={editing === 'new' ? null : editing} roles={roles} departments={departments} close={() => setEditing(null)} />}
    </>
  );
}

function RoleForm({ row, close }: { row: Role | null; close: () => void }) {
  const { t } = useI18n();
  const { can } = useAuth();
  const catalog = useQuery({ queryKey: ['permissions'], queryFn: () => api<string[]>('/permissions') });
  const schema = z.object({
    code: row ? z.string() : z.string().regex(/^[a-z][a-z0-9_]{1,59}$/, 'codeFormat'),
    name: z.string().trim().min(2, 'required').max(120),
    permissions: z.array(z.string()),
  });
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(schema), defaultValues: { code: row?.code ?? '', name: row?.name ?? '', permissions: row?.permissions ?? [] } });
  const save = useOrgMutation<z.infer<typeof schema>>((v, base) => row
    ? api(`${base}/roles/${row.id}`, 'PATCH', { name: v.name, permissions: v.permissions })
    : api(`${base}/roles`, 'POST', v), close);
  return (
    <Modal title={t(row ? 'roles.edit' : 'roles.new')} onClose={close}>
      {!catalog.data ? <Loading /> : (
        <form noValidate className="space-y-4" onSubmit={handleSubmit((v) => save.mutate(v))}>
          <Alert error={save.error} />
          {!row && <Field label={t('common.code')} error={errors.code?.message}><input className="input" {...register('code')} /></Field>}
          <Field label={t('common.name')} error={errors.name?.message}><input className="input" {...register('name')} /></Field>
          <fieldset>
            <legend className="mb-2 text-sm font-medium">{t('roles.permissions')}</legend>
            <div className="grid gap-1.5 sm:grid-cols-2">
              {catalog.data.map((p) => (
                <label key={p} className={`flex items-center gap-2 text-sm ${can(p) ? '' : 'text-slate-400'}`}>
                  {/* Not `disabled`: react-hook-form drops disabled values from the submission. */}
                  <input type="checkbox" value={p} onClick={(e) => { if (!can(p)) e.preventDefault(); }} aria-disabled={!can(p)} {...register('permissions')} />
                  {t(`permission.${p}` as MessageKey)}
                </label>
              ))}
            </div>
          </fieldset>
          <FormActions onCancel={close} busy={save.isPending} />
        </form>
      )}
    </Modal>
  );
}

export function RolesPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const holds = useHolds();
  const roles = useOrgQuery<Role[]>('/roles');
  const [editing, setEditing] = useState<Role | 'new' | null>(null);
  const [removing, setRemoving] = useState<Role | null>(null);
  const remove = useOrgMutation<Role>((r, base) => api(`${base}/roles/${r.id}`, 'DELETE'), () => setRemoving(null));
  const manage = can('roles.manage');

  const columns: Column<Role>[] = [
    { header: t('common.name'), cell: (r) => <><span className="font-medium">{roleName(t, r.code, r.name)}</span><code className="block text-xs text-slate-500">{r.code}</code></> },
    { header: t('common.status'), cell: (r) => <Badge tone={r.locked ? 'amber' : r.is_system ? 'navy' : 'green'}>{t(r.locked ? 'roles.locked' : r.is_system ? 'roles.system' : 'roles.custom')}</Badge> },
    { header: t('roles.permissions'), cell: (r) => <span title={r.permissions.map((p) => t(`permission.${p}` as MessageKey)).join('\n')}>{r.permissions.length}</span> },
    { header: t('roles.members'), cell: (r) => r.member_count },
  ];
  if (manage) columns.push({
    header: t('common.actions'), className: 'text-right whitespace-nowrap', cell: (r) => r.locked || !holds(r.permissions) ? '—' : <span className="inline-flex gap-3">
      <Button variant="link" onClick={() => setEditing(r)}>{t('common.edit')}</Button>
      {!r.is_system && r.member_count === 0 && <Button variant="link" className="text-red-700!" onClick={() => { remove.reset(); setRemoving(r); }}>{t('common.delete')}</Button>}
    </span>,
  });

  return (
    <>
      <PageHeader title={t('nav.roles')} action={manage && <Button onClick={() => setEditing('new')}><Plus className="size-4" />{t('roles.new')}</Button>} />
      <div className="card">
        {roles.error ? <ErrorState error={roles.error} retry={() => void roles.refetch()} /> : !roles.data ? <Loading /> : <DataTable columns={columns} rows={roles.data} />}
      </div>
      {editing && <RoleForm row={editing === 'new' ? null : editing} close={() => setEditing(null)} />}
      {removing && (
        <Modal title={t('common.confirm')} onClose={() => setRemoving(null)}>
          <div className="space-y-4">
            <Alert error={remove.error} />
            <p className="text-sm">{t('roles.deleteConfirm', { name: removing.name })}</p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setRemoving(null)}>{t('common.cancel')}</Button>
              <Button variant="danger" busy={remove.isPending} onClick={() => remove.mutate(removing)}>{t('common.delete')}</Button>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
