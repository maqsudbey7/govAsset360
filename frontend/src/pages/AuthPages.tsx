import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation } from '@tanstack/react-query';
import { Landmark } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router';
import { z } from 'zod';
import { api } from '../api/client';
import { Alert, Button, Field } from '../components/ui';
import { useAuth } from '../hooks/useAuth';
import { useI18n } from '../i18n';
import { LanguageSelect } from '../layouts/AppLayout';
import * as rules from '../utils/forms';

function AuthFrame({ title, children }: { title: string; children: ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <section className="hidden flex-col justify-between bg-gradient-to-br from-navy-900 to-navy-700 p-12 text-white lg:flex">
        <div className="flex items-center gap-3"><Landmark className="size-8" /><span className="text-2xl font-semibold">GovAsset 360</span></div>
        <div className="max-w-lg">
          <p className="mb-3 text-sm tracking-wide text-navy-100 uppercase">{t('app.tagline')}</p>
          <h2 className="text-3xl leading-tight font-semibold">{t('auth.heroTitle')}</h2>
          <p className="mt-4 text-navy-100">{t('auth.heroText')}</p>
        </div>
        <p className="text-xs text-navy-100/70">{t('app.disclaimer')}</p>
      </section>
      <main className="flex flex-col p-6">
        <div className="flex justify-end"><LanguageSelect /></div>
        <div className="m-auto w-full max-w-sm">
          <div className="mb-6 flex items-center gap-2 text-navy-800 lg:hidden"><Landmark className="size-6" /><span className="text-lg font-semibold">GovAsset 360</span></div>
          <h1 className="mb-1 text-2xl font-semibold text-navy-900">{title}</h1>
          {children}
        </div>
      </main>
    </div>
  );
}

export function LoginPage() {
  const { t } = useI18n();
  const { signIn } = useAuth();
  const schema = z.object({ email: rules.required, password: rules.required });
  const { register, handleSubmit, formState } = useForm({ resolver: zodResolver(schema), defaultValues: { email: '', password: '' } });
  const mutation = useMutation({ mutationFn: (v: { email: string; password: string }) => signIn(v.email, v.password) });
  return (
    <AuthFrame title={t('auth.title')}>
      <p className="mb-6 text-sm text-slate-500">{t('auth.subtitle')}</p>
      <form noValidate className="space-y-4" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <Alert error={mutation.error} />
        <Field label={t('auth.email')} error={formState.errors.email?.message}><input type="text" autoComplete="username" autoCapitalize="none" className="input" {...register('email')} /></Field>
        <Field label={t('auth.password')} error={formState.errors.password?.message}><input type="password" autoComplete="current-password" className="input" {...register('password')} /></Field>
        <Button type="submit" busy={mutation.isPending} className="w-full">{t('auth.submit')}</Button>
        <Link to="/forgot-password" className="block text-center text-sm text-navy-600 hover:underline">{t('auth.forgot')}</Link>
      </form>
    </AuthFrame>
  );
}

export function ForgotPasswordPage() {
  const { t } = useI18n();
  const { register, handleSubmit, formState } = useForm({ resolver: zodResolver(z.object({ email: rules.email })), defaultValues: { email: '' } });
  const mutation = useMutation({ mutationFn: (v: { email: string }) => api('/auth/forgot-password', 'POST', v) });
  return (
    <AuthFrame title={t('auth.forgotTitle')}>
      <p className="mb-6 text-sm text-slate-500">{t('auth.forgotHint')}</p>
      <form noValidate className="space-y-4" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <Alert error={mutation.error} success={mutation.isSuccess ? t('auth.sent') : undefined} />
        <Field label={t('auth.email')} error={formState.errors.email?.message}><input type="email" className="input" {...register('email')} /></Field>
        <Button type="submit" busy={mutation.isPending} className="w-full">{t('auth.sendLink')}</Button>
        <Link to="/" className="block text-center text-sm text-navy-600 hover:underline">{t('auth.back')}</Link>
      </form>
    </AuthFrame>
  );
}

export function ResetPasswordPage() {
  const { t } = useI18n();
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '');
  const { register, handleSubmit, formState } = useForm({ resolver: zodResolver(z.object({ new_password: rules.newPassword })), defaultValues: { new_password: '' } });
  const mutation = useMutation({ mutationFn: (v: { new_password: string }) => api('/auth/reset-password', 'POST', { token, ...v }) });
  return (
    <AuthFrame title={t('auth.forgotTitle')}>
      <form noValidate className="mt-6 space-y-4" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
        <Alert error={mutation.error} success={mutation.isSuccess ? t('auth.resetDone') : undefined} />
        {!mutation.isSuccess && <>
          <Field label={t('auth.newPassword')} hint={t('auth.passwordRule')} error={formState.errors.new_password?.message}><input type="password" autoComplete="new-password" className="input" {...register('new_password')} /></Field>
          <Button type="submit" busy={mutation.isPending} className="w-full">{t('common.save')}</Button>
        </>}
        <Link to="/" className="block text-center text-sm text-navy-600 hover:underline">{t('auth.back')}</Link>
      </form>
    </AuthFrame>
  );
}

export function ChangePasswordForm() {
  const { t } = useI18n();
  const { reload } = useAuth();
  const schema = z.object({ current_password: rules.required, new_password: rules.newPassword });
  const { register, handleSubmit, reset, formState } = useForm({ resolver: zodResolver(schema), defaultValues: { current_password: '', new_password: '' } });
  const mutation = useMutation({
    mutationFn: (v: z.infer<typeof schema>) => api('/auth/change-password', 'POST', v),
    onSuccess: async () => { reset(); await reload(); },
  });
  return (
    <form noValidate className="space-y-4" onSubmit={handleSubmit((v) => mutation.mutate(v))}>
      <Alert error={mutation.error} success={mutation.isSuccess ? t('common.saved') : undefined} />
      <Field label={t('auth.currentPassword')} error={formState.errors.current_password?.message}><input type="password" autoComplete="current-password" className="input" {...register('current_password')} /></Field>
      <Field label={t('auth.newPassword')} hint={t('auth.passwordRule')} error={formState.errors.new_password?.message}><input type="password" autoComplete="new-password" className="input" {...register('new_password')} /></Field>
      <Button type="submit" busy={mutation.isPending}>{t('auth.changeTitle')}</Button>
    </form>
  );
}

export function ForcedPasswordPage() {
  const { t } = useI18n();
  const { signOut } = useAuth();
  return (
    <AuthFrame title={t('auth.changeTitle')}>
      <p className="mb-6 text-sm text-slate-500">{t('auth.mustChange')}</p>
      <ChangePasswordForm />
      <Button variant="link" className="mt-4" onClick={() => void signOut()}>{t('nav.logout')}</Button>
    </AuthFrame>
  );
}
