import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { api } from '../api/client';
import { Alert, Badge, Button, DataTable, ErrorState, Field, FormActions, Loading, Modal, PageHeader } from '../components/ui';
import { useOrgMutation, useOrgQuery } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { LOCALES, useI18n, type MessageKey } from '../i18n';
import type { Organization } from '../types';
import * as rules from '../utils/forms';

const TYPES = ['government_agency', 'airport', 'university', 'hospital', 'school', 'municipal', 'state_enterprise', 'private'] as const;

const schema = z.object({
  name: rules.name,
  org_type: z.enum(TYPES),
  registration_number: z.string().max(80),
  tax_id: z.string().max(80),
  address: z.string().max(400),
  phone: z.string().max(50),
  email: z.union([z.literal(''), rules.email]),
  default_currency: z.string().regex(/^[A-Z]{3}$/, 'validation_error'),
  default_locale: z.enum(['uz', 'ru', 'en']),
  timezone: z.string().min(1, 'required').max(64),
});

function ProfileForm({ organization }: { organization: Organization }) {
  const { t } = useI18n();
  const { can, reload } = useAuth();
  const editable = can('organization.update');
  const { register, handleSubmit, formState: { errors } } = useForm({
    resolver: zodResolver(schema),
    defaultValues: {
      name: organization.name,
      org_type: organization.org_type as (typeof TYPES)[number],
      registration_number: organization.registration_number ?? '',
      tax_id: organization.tax_id ?? '',
      address: organization.address ?? '',
      phone: organization.phone ?? '',
      email: organization.email ?? '',
      default_currency: organization.settings.default_currency ?? 'UZS',
      default_locale: organization.settings.default_locale ?? 'uz',
      timezone: organization.settings.timezone ?? 'Asia/Tashkent',
    },
  });
  const save = useOrgMutation<z.infer<typeof schema>>(({ default_currency, default_locale, timezone, ...v }, base) => api(base, 'PATCH', {
    name: v.name,
    org_type: v.org_type,
    registration_number: rules.orNull(v.registration_number),
    tax_id: rules.orNull(v.tax_id),
    address: rules.orNull(v.address),
    phone: rules.orNull(v.phone),
    email: rules.orNull(v.email),
    settings: { default_currency, default_locale, timezone },
  }), () => void reload());

  // readOnly (not disabled) so values stay in the form state.
  const input = (label: string, field: 'name' | 'registration_number' | 'tax_id' | 'address' | 'phone' | 'email' | 'default_currency' | 'timezone') => (
    <Field label={label} error={errors[field]?.message}><input className="input read-only:bg-slate-100" readOnly={!editable} {...register(field)} /></Field>
  );
  return (
    <form noValidate className="card space-y-4 p-5" onSubmit={handleSubmit((v) => save.mutate(v))}>
      <Alert error={save.error} success={save.isSuccess ? t('common.saved') : undefined} />
      <fieldset disabled={!editable} className="grid gap-4 md:grid-cols-2">
        {input(t('common.name'), 'name')}
        <Field label={t('org.type')}>
          <select className="input" {...register('org_type')}>{TYPES.map((v) => <option key={v} value={v}>{t(`orgType.${v}`)}</option>)}</select>
        </Field>
        {input(t('org.registration'), 'registration_number')}
        {input(t('org.taxId'), 'tax_id')}
        {input(t('common.address'), 'address')}
        {input(t('org.phone'), 'phone')}
        {input(t('org.email'), 'email')}
        {input(t('org.currency'), 'default_currency')}
        <Field label={t('org.language')}>
          <select className="input" {...register('default_locale')}>{Object.entries(LOCALES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        </Field>
        {input(t('org.timezone'), 'timezone')}
      </fieldset>
      {editable && <Button type="submit" busy={save.isPending}>{t('common.save')}</Button>}
    </form>
  );
}

export function OrganizationPage() {
  const { t } = useI18n();
  const { data, error, refetch } = useOrgQuery<Organization>('');
  return (
    <>
      <PageHeader title={t('org.title')} />
      {error ? <ErrorState error={error} retry={() => void refetch()} /> : !data ? <Loading /> : <ProfileForm key={data.id} organization={data} />}
    </>
  );
}

function NewOrganization({ close }: { close: () => void }) {
  const { t } = useI18n();
  const { reload } = useAuth();
  const create = z.object({ name: rules.name, slug: z.string().regex(/^[a-z0-9]+(-[a-z0-9]+)*$/, 'slugFormat').min(2, 'slugFormat').max(80), org_type: z.enum(TYPES) });
  const { register, handleSubmit, formState: { errors } } = useForm({ resolver: zodResolver(create), defaultValues: { name: '', slug: '', org_type: 'government_agency' as const } });
  const save = useMutation({ mutationFn: (v: z.infer<typeof create>) => api('/organizations', 'POST', v), onSuccess: async () => { await reload(); close(); } });
  return (
    <Modal title={t('org.new')} onClose={close}>
      <form noValidate className="space-y-4" onSubmit={handleSubmit((v) => save.mutate(v))}>
        <Alert error={save.error} />
        <Field label={t('common.name')} error={errors.name?.message}><input className="input" {...register('name')} /></Field>
        <Field label={t('org.slug')} error={errors.slug?.message}><input className="input" {...register('slug')} /></Field>
        <Field label={t('org.type')}><select className="input" {...register('org_type')}>{TYPES.map((v) => <option key={v} value={v}>{t(`orgType.${v}`)}</option>)}</select></Field>
        <FormActions onCancel={close} busy={save.isPending} submit={t('common.create')} />
      </form>
    </Modal>
  );
}

export function OrganizationsPage() {
  const { t } = useI18n();
  const { me } = useAuth();
  const [creating, setCreating] = useState(false);
  const list = useQuery({ queryKey: ['organizations', me?.memberships.length], queryFn: () => api<Organization[]>('/organizations') });
  return (
    <>
      <PageHeader title={t('org.listTitle')} action={<Button onClick={() => setCreating(true)}><Plus className="size-4" />{t('org.new')}</Button>} />
      <div className="card">
        {list.error ? <ErrorState error={list.error} retry={() => void list.refetch()} /> : !list.data ? <Loading /> : (
          <DataTable rows={list.data} columns={[
            { header: t('common.name'), cell: (o) => <span className="font-medium">{o.name} {o.is_demo && <Badge tone="amber">{t('org.demoBadge')}</Badge>}</span> },
            { header: t('org.slug'), cell: (o) => <code className="text-xs">{o.slug}</code> },
            { header: t('org.type'), cell: (o) => t(`orgType.${o.org_type}` as MessageKey) },
          ]} />
        )}
      </div>
      {creating && <NewOrganization close={() => setCreating(false)} />}
    </>
  );
}
