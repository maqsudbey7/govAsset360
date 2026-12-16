import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { Alert, Badge, Button, DataTable, ErrorState, Loading, PageHeader } from '../components/ui';
import { useAuth } from '../hooks/useAuth';
import { useI18n } from '../i18n';
import type { Session } from '../types';
import { ChangePasswordForm } from './AuthPages';

export function ProfilePage() {
  const { t, locale } = useI18n();
  const { me, signOut } = useAuth();
  const client = useQueryClient();
  const sessions = useQuery({ queryKey: ['sessions'], queryFn: () => api<Session[]>('/auth/sessions') });
  const revoke = useMutation({ mutationFn: (id: string) => api(`/auth/sessions/${id}`, 'DELETE'), onSuccess: () => client.invalidateQueries({ queryKey: ['sessions'] }) });
  const all = useMutation({ mutationFn: () => api('/auth/logout-all', 'POST'), onSuccess: signOut });
  const date = new Intl.DateTimeFormat(locale === 'en' ? 'en-GB' : locale === 'ru' ? 'ru-RU' : 'uz-UZ', { dateStyle: 'short', timeStyle: 'short' });
  return (
    <>
      <PageHeader title={t('profile.title')} />
      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        <section className="card p-5">
          <p className="font-medium">{me?.full_name}</p>
          <p className="mb-5 text-sm text-slate-500">{me?.email}</p>
          <ChangePasswordForm />
        </section>
        <section className="card min-w-0 self-start">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 p-4">
            <h2 className="text-sm font-semibold text-navy-900">{t('profile.sessions')}</h2>
            <Button variant="secondary" busy={all.isPending} onClick={() => all.mutate()}>{t('profile.signOutAll')}</Button>
          </div>
          <Alert error={revoke.error ?? all.error} />
          {sessions.error ? <ErrorState error={sessions.error} /> : !sessions.data ? <Loading /> : (
            <DataTable rows={sessions.data} columns={[
              { header: 'IP', cell: (s) => s.ip_address ?? '—' },
              { header: 'User agent', cell: (s) => <span className="block max-w-xs truncate text-xs" title={s.user_agent ?? ''}>{s.user_agent ?? '—'}</span> },
              { header: t('profile.lastUsed'), cell: (s) => date.format(new Date(s.last_used_at)) },
              { header: t('common.actions'), className: 'text-right whitespace-nowrap', cell: (s) => s.current ? <Badge tone="green">{t('profile.current')}</Badge> : <Button variant="link" onClick={() => revoke.mutate(s.id)}>{t('profile.revoke')}</Button> },
            ]} />
          )}
        </section>
      </div>
    </>
  );
}
