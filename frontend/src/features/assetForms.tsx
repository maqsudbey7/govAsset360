import { api } from '../api/client';
import { AutoForm, nullable, type FieldSpec } from '../components/AutoForm';
import { Loading, Modal } from '../components/ui';
import { useAuth } from '../hooks/useAuth';
import { useI18n } from '../i18n';
import type { Asset, Building, Category, Department, Employee, Room } from '../types';
import { useOptions, useOrgMutation, useOrgQuery } from './useOrgData';
import type { Page } from '../types';

export const CONDITIONS = ['NEW', 'GOOD', 'FAIR', 'POOR', 'UNUSABLE'] as const;
export const STATUSES = ['ACTIVE', 'IN_USE', 'IN_STORAGE', 'UNDER_MAINTENANCE', 'DAMAGED', 'MISSING', 'TRANSFER_PENDING', 'DISPOSED'] as const;

export const toOptions = (items: { id: string; name: string }[]) => items.map((i) => ({ value: i.id, label: i.name }));

export function useRoomOptions(enabled = true) {
  const buildings = useOptions<Building>('/buildings', enabled);
  const rooms = useOrgQuery<Page<Room>>('/rooms', { page_size: 500, active: true }, enabled).data?.items ?? [];
  return rooms.map((r) => ({ value: r.id, label: `${buildings.find((b) => b.id === r.building_id)?.name ?? ''} · ${r.floor} · ${r.code} ${r.name}` }));
}

export function AssetForm({ row, close }: { row: Asset | null; close: () => void }) {
  const { t } = useI18n();
  const { can } = useAuth();
  const categories = useOrgQuery<Page<Category>>('/categories', { page_size: 200 });
  const departments = useOptions<Department>('/departments', true);
  const rooms = useRoomOptions(!row);
  const save = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}/assets${row ? `/${row.id}` : ''}`, row ? 'PATCH' : 'POST', v), close);

  const fields: FieldSpec[] = [
    { name: 'inventory_number', label: t('asset.inventoryNumber'), required: true },
    { name: 'name', label: t('common.name'), required: true },
    { name: 'category_id', label: t('asset.category'), type: 'select', required: true, options: toOptions((categories.data?.items ?? []).filter((c) => c.is_active || c.id === row?.category_id)) },
    { name: 'condition', label: t('asset.condition'), type: 'select', required: true, options: CONDITIONS.map((c) => ({ value: c, label: t(`condition.${c}`) })) },
    { name: 'manufacturer', label: t('asset.manufacturer') },
    { name: 'model', label: t('asset.model') },
    { name: 'serial_number', label: t('asset.serial') },
    { name: 'supplier', label: t('asset.supplier') },
    { name: 'acquisition_date', label: t('asset.acquired'), type: 'date' },
    { name: 'acquisition_value', label: t('asset.value'), type: 'number' },
    { name: 'currency', label: t('org.currency') },
    { name: 'warranty_until', label: t('asset.warranty'), type: 'date' },
    { name: 'warranty_notes', label: t('asset.warrantyNotes'), wide: true },
    // Location and department can be set only at registration; later changes need approval.
    ...(row ? [] : [
      { name: 'department_id', label: t('asset.department'), type: 'select' as const, options: toOptions(departments.filter((d) => d.is_active)) },
      ...(can('locations.read') ? [{ name: 'room_id', label: t('asset.room'), type: 'select' as const, options: rooms }] : []),
    ]),
    { name: 'description', label: t('asset.description'), type: 'textarea', wide: true },
    { name: 'notes', label: t('asset.notes'), type: 'textarea', wide: true },
    { name: 'allow_duplicate_serial', label: t('asset.allowDuplicate'), type: 'checkbox' },
  ];
  const initial = Object.fromEntries(fields.map((f) => [f.name, f.type === 'checkbox' ? false : String(row?.[f.name as keyof Asset] ?? (f.name === 'condition' ? 'GOOD' : ''))]));

  return (
    <Modal title={t(row ? 'asset.edit' : 'asset.new')} onClose={close}>
      {!categories.data ? <Loading /> : <AutoForm fields={fields} initial={initial} busy={save.isPending} error={save.error} onCancel={close}
        onSubmit={(values) => {
          const body = nullable(values);
          // Omitted rather than null, so the server applies its defaults.
          if (!body.currency) delete body.currency;
          save.mutate(body);
        }} />}
    </Modal>
  );
}

export type RequestKind = 'assign' | 'unassign' | 'transfer' | 'relocate' | 'status' | 'decommission' | 'dispose';

export function RequestForm({ asset, kind, close }: { asset: Asset; kind: RequestKind; close: () => void }) {
  const { t } = useI18n();
  const departments = useOptions<Department>('/departments', kind === 'transfer');
  const employees = useOptions<Employee>('/employees', kind === 'assign' || kind === 'transfer');
  const rooms = useRoomOptions(kind === 'relocate' || kind === 'transfer');
  const send = useOrgMutation<Record<string, unknown>>((v, base) => api(`${base}/assets/${asset.id}/requests`, 'POST', v), close);
  const people = toOptions(employees.filter((e) => e.is_active));

  const fields: FieldSpec[] = [];
  if (kind === 'assign') fields.push({ name: 'employee_id', label: t('asset.employee'), type: 'select', required: true, options: people, wide: true });
  if (kind === 'transfer') fields.push(
    { name: 'department_id', label: t('asset.department'), type: 'select', required: true, options: toOptions(departments.filter((d) => d.is_active && d.id !== asset.department_id)), wide: true },
    { name: 'room_id', label: t('asset.room'), type: 'select', options: rooms, wide: true },
    { name: 'employee_id', label: t('asset.employee'), type: 'select', options: people, wide: true },
  );
  if (kind === 'relocate') fields.push({ name: 'room_id', label: t('asset.room'), type: 'select', required: true, options: rooms, wide: true });
  if (kind === 'status') fields.push({ name: 'status', label: t('common.status'), type: 'select', required: true, wide: true, options: STATUSES.filter((s) => s !== 'TRANSFER_PENDING' && s !== 'DISPOSED').map((s) => ({ value: s, label: t(`status.${s}`) })) });
  fields.push({ name: 'reason', label: t('asset.reason'), type: 'textarea', required: true, wide: true });

  return (
    <Modal title={t(`request.${kind}`)} onClose={close}>
      <AutoForm fields={fields} busy={send.isPending} error={send.error} submit={t('request.send')} onCancel={close}
        onSubmit={(values) => send.mutate({ kind, ...nullable(values) })} />
    </Modal>
  );
}
