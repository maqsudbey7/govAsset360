import { Boxes, CheckSquare, Contact, DoorOpen, Tags, Building2, ChevronRight, GitBranch, Landmark, LayoutDashboard, LogOut, Menu, Network, ShieldCheck, UserRound, Users } from 'lucide-react';
import { useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router';
import { api } from '../api/client';
import { Empty } from '../components/ui';
import { useAuth } from '../hooks/useAuth';
import { LOCALES, useI18n, type Locale, type MessageKey } from '../i18n';

const NAV = [
  { to: '/', key: 'nav.dashboard', icon: LayoutDashboard, permission: 'dashboard.read' },
  { to: '/assets', key: 'nav.assets', icon: Boxes, permission: 'assets.read' },
  { to: '/approvals', key: 'nav.approvals', icon: CheckSquare, permission: 'assets.read' },
  { to: '/employees', key: 'nav.employees', icon: Contact, permission: 'employees.read' },
  { to: '/locations', key: 'nav.locations', icon: DoorOpen, permission: 'locations.read' },
  { to: '/categories', key: 'nav.categories', icon: Tags, permission: 'categories.manage' },
  { to: '/organization', key: 'nav.organization', icon: Building2, permission: 'organization.read' },
  { to: '/departments', key: 'nav.departments', icon: Network, permission: 'departments.read' },
  { to: '/branches', key: 'nav.branches', icon: GitBranch, permission: 'branches.read' },
  { to: '/users', key: 'nav.users', icon: Users, permission: 'users.read' },
  { to: '/roles', key: 'nav.roles', icon: ShieldCheck, permission: 'roles.read' },
] as const;

export function LanguageSelect({ onChange }: { onChange?: (l: Locale) => void }) {
  const { locale, setLocale } = useI18n();
  return (
    <select aria-label="Language" className="input w-auto! py-1.5!" value={locale} onChange={(e) => { const next = e.target.value as Locale; setLocale(next); onChange?.(next); }}>
      {Object.entries(LOCALES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select>
  );
}

export function AppLayout() {
  const { me, organization, selectOrganization, can, signOut, reload } = useAuth();
  const { t } = useI18n();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  if (!me) return null;

  const items = NAV.filter((item) => can(item.permission));
  const current = [...items.map((i) => ({ to: i.to as string, key: i.key as MessageKey })), { to: '/organizations', key: 'nav.organizations' as MessageKey }, { to: '/profile', key: 'nav.profile' as MessageKey }].find((i) => i.to === pathname);
  const link = ({ isActive }: { isActive: boolean }) => `flex items-center gap-3 rounded-md px-3 py-2 text-sm ${isActive ? 'bg-white/15 font-medium text-white' : 'text-navy-100 hover:bg-white/10'}`;
  const saveLocale = (locale: Locale) => { api('/auth/me', 'PATCH', { locale }).then(reload).catch(() => undefined); };

  return (
    <div className="min-h-screen lg:pl-64">
      {open && <div className="fixed inset-0 z-20 bg-navy-900/40 lg:hidden" onClick={() => setOpen(false)} />}
      <aside className={`fixed inset-y-0 left-0 z-30 flex w-64 flex-col bg-navy-900 p-3 transition-transform lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="mb-4 flex items-center gap-2.5 px-2 py-2 text-white"><Landmark className="size-6" /><span className="text-lg font-semibold tracking-tight">GovAsset 360</span></div>
        <nav className="flex-1 space-y-1 overflow-y-auto" onClick={() => setOpen(false)}>
          {items.map(({ to, key, icon: Icon }) => <NavLink key={to} to={to} end className={link}><Icon className="size-4" />{t(key)}</NavLink>)}
          {me.is_platform_admin && <NavLink to="/organizations" className={link}><Landmark className="size-4" />{t('nav.organizations')}</NavLink>}
          <NavLink to="/profile" className={link}><UserRound className="size-4" />{t('nav.profile')}</NavLink>
        </nav>
        <p className="px-2 pt-3 text-[11px] leading-4 text-navy-100/60">{t('app.disclaimer')}</p>
      </aside>

      {organization?.is_demo && <div className="bg-amber-300 px-4 py-1 text-center text-xs font-semibold text-amber-950">{t('app.demo')}</div>}
      <header className="sticky top-0 z-10 flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-4 py-2.5">
        <button type="button" className="rounded p-1.5 hover:bg-slate-100 lg:hidden" aria-label={t('nav.menu')} onClick={() => setOpen(true)}><Menu className="size-5" /></button>
        {organization && (
          <select aria-label={t('common.organization')} className="input w-auto! max-w-[16rem] py-1.5! font-medium" value={organization.organization_id} onChange={(e) => selectOrganization(e.target.value)}>
            {me.memberships.map((m) => <option key={m.organization_id} value={m.organization_id}>{m.organization_name}</option>)}
          </select>
        )}
        <div className="ml-auto flex items-center gap-3">
          <LanguageSelect onChange={saveLocale} />
          <Link to="/profile" className="hidden text-right sm:block">
            <span className="block text-sm font-medium">{me.full_name}</span>
            <span className="block text-xs text-slate-500">{me.is_platform_admin ? t('role.platform') : organization?.role_code ? roleName(t, organization.role_code, organization.role_name) : me.email}</span>
          </Link>
          <button type="button" className="rounded p-2 text-slate-500 hover:bg-slate-100" title={t('nav.logout')} aria-label={t('nav.logout')} onClick={() => void signOut()}><LogOut className="size-4" /></button>
        </div>
      </header>

      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        <nav aria-label="Breadcrumb" className="mb-3 flex items-center gap-1 text-xs text-slate-500">
          <span>{organization?.organization_name ?? 'GovAsset 360'}</span>
          {current && <><ChevronRight className="size-3" /><span aria-current="page" className="text-slate-700">{t(current.key)}</span></>}
        </nav>
        {/* Remount pages when the organization changes so no state leaks between tenants. */}
        {organization || me.is_platform_admin ? <div key={organization?.organization_id}><Outlet /></div> : <Empty />}
      </main>
    </div>
  );
}

export function roleName(t: (k: MessageKey) => string, code: string, fallback: string | null) {
  const key = `role.${code}` as MessageKey;
  const text = t(key);
  return text === key ? (fallback ?? code) : text;
}
