import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BarChart3, Bell, BookOpen, Boxes, Building2, CarFront, CheckSquare, ClipboardCheck, Contact, DoorOpen, FileText, GitBranch,
  HardDrive, History, Home, Landmark, LogOut, Map, Menu, Network, Plug, QrCode, Receipt, Search, ShieldCheck, Tags, TrendingDown,
  UserRound, Users, Warehouse, Wrench, type LucideIcon,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router';
import { api, socketToken } from '../api/client';
import { Button, Empty } from '../components/ui';
import { useOrgQuery } from '../features/useOrgData';
import { useAuth } from '../hooks/useAuth';
import { LOCALES, useI18n, type Locale, type MessageKey } from '../i18n';

type Item = { to: string; key: MessageKey; icon: LucideIcon; permission?: string };

const NAV: { group: MessageKey; items: Item[] }[] = [
  { group: 'nav.g_main', items: [
    { to: '/', key: 'nav.home', icon: Home, permission: 'dashboard.read' },
    { to: '/scan', key: 'nav.scan', icon: QrCode, permission: 'assets.read' },
    { to: '/approvals', key: 'nav.approvals', icon: CheckSquare, permission: 'assets.read' },
  ] },
  { group: 'nav.g_assets', items: [
    { to: '/assets', key: 'nav.assets', icon: Boxes, permission: 'assets.read' },
    { to: '/inventory', key: 'nav.inventory', icon: ClipboardCheck, permission: 'inventory.read' },
    { to: '/facilities', key: 'nav.facilities', icon: Map, permission: 'locations.read' },
  ] },
  { group: 'nav.g_ops', items: [
    { to: '/maintenance', key: 'nav.maintenance', icon: Wrench, permission: 'maintenance.read' },
    { to: '/warehouse', key: 'nav.warehouse', icon: Warehouse, permission: 'warehouse.read' },
    { to: '/vehicles', key: 'nav.vehicles', icon: CarFront, permission: 'vehicles.read' },
    { to: '/contracts', key: 'nav.contracts', icon: FileText, permission: 'contracts.read' },
    { to: '/expenses', key: 'nav.expenses', icon: Receipt, permission: 'expenses.read' },
  ] },
  { group: 'nav.g_control', items: [
    { to: '/reports', key: 'nav.reports', icon: BarChart3, permission: 'reports.read' },
    { to: '/audit', key: 'nav.audit', icon: History, permission: 'audit.read' },
  ] },
  { group: 'nav.g_admin', items: [
    { to: '/employees', key: 'nav.employees', icon: Contact, permission: 'employees.read' },
    { to: '/locations', key: 'nav.locations', icon: DoorOpen, permission: 'locations.read' },
    { to: '/categories', key: 'nav.categories', icon: Tags, permission: 'categories.manage' },
    { to: '/valuation', key: 'nav.valuation', icon: TrendingDown, permission: 'valuation.read' },
    { to: '/departments', key: 'nav.departments', icon: Network, permission: 'departments.read' },
    { to: '/branches', key: 'nav.branches', icon: GitBranch, permission: 'branches.read' },
    { to: '/users', key: 'nav.users', icon: Users, permission: 'users.read' },
    { to: '/roles', key: 'nav.roles', icon: ShieldCheck, permission: 'roles.read' },
    { to: '/organization', key: 'nav.organization', icon: Building2, permission: 'organization.read' },
    { to: '/integrations', key: 'nav.integrations', icon: Plug, permission: 'organization.read' },
  ] },
];

export function LanguageSelect({ onChange }: { onChange?: (l: Locale) => void }) {
  const { locale, setLocale } = useI18n();
  return (
    <select aria-label="Language" className="input w-auto! py-1.5!" value={locale} onChange={(e) => { const next = e.target.value as Locale; setLocale(next); onChange?.(next); }}>
      {Object.entries(LOCALES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select>
  );
}

function useClickAway(close: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const handle = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) close(); };
    document.addEventListener('mousedown', handle);
    return () => document.removeEventListener('mousedown', handle);
  });
  return ref;
}

interface Hit { type: string; title: string; subtitle: string; link: string }

function GlobalSearch() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const [text, setText] = useState('');
  const [open, setOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const ref = useClickAway(() => setOpen(false));
  const hits = useOrgQuery<Hit[]>('/search', { q: text.trim() }, text.trim().length >= 2);
  useEffect(() => {
    const handle = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); input.current?.focus(); } };
    window.addEventListener('keydown', handle);
    return () => window.removeEventListener('keydown', handle);
  }, []);
  const go = (link: string) => { setOpen(false); setText(''); void navigate(link); };
  return (
    <div ref={ref} className="relative order-last w-full sm:order-none sm:max-w-md sm:flex-1">
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-slate-400" />
      <input ref={input} className="input bg-slate-50! pl-9!" placeholder={t('ux.search')} aria-label={t('ux.search')} value={text}
        onFocus={() => setOpen(true)} onChange={(e) => { setText(e.target.value); setOpen(true); }}
        onKeyDown={(e) => { if (e.key === 'Enter' && hits.data?.[0]) go(hits.data[0].link); if (e.key === 'Escape') setOpen(false); }} />
      {open && text.trim().length >= 2 && (
        <ul className="card absolute z-30 mt-2 max-h-96 w-full overflow-y-auto p-1">
          {!hits.data?.length ? <li className="px-3 py-2 text-sm text-slate-500">{t('ux.noResults')}</li> : hits.data.map((h) => (
            <li key={h.link + h.title + h.subtitle}><button type="button" className="block w-full rounded-lg px-3 py-2 text-left hover:bg-navy-50" onClick={() => go(h.link)}>
              <span className="block text-sm font-medium">{h.title}</span><span className="text-xs text-slate-500">{h.subtitle}</span>
            </button></li>
          ))}
        </ul>
      )}
    </div>
  );
}

interface Inbox { unread: number; muted: string[]; items: { id: number; kind: string; params: Record<string, string | number>; link: string; read: boolean; at: string }[] }

function Notifications() {
  const { t } = useI18n();
  const { organization } = useAuth();
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const ref = useClickAway(() => setOpen(false));
  const id = organization?.organization_id;
  const inbox = useQuery({ queryKey: ['inbox', id], queryFn: () => api<Inbox>(`/organizations/${id}/notifications`), enabled: !!id, refetchInterval: 120_000 });

  // Live updates: the server pushes the unread count; reconnect when it closes the socket.
  useEffect(() => {
    if (!id) return;
    let socket: WebSocket;
    let timer: number;
    let stopped = false;
    const connect = () => {
      const token = socketToken();
      if (!token) { timer = window.setTimeout(connect, 5000); return; }
      socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/v1/organizations/${id}/ws`);
      socket.onopen = () => socket.send(token);
      socket.onmessage = () => void client.invalidateQueries({ queryKey: ['inbox', id] });
      socket.onclose = () => { if (!stopped) timer = window.setTimeout(connect, 15_000); };
    };
    connect();
    return () => { stopped = true; window.clearTimeout(timer); socket?.close(); };
  }, [id, client]);

  const refresh = () => client.invalidateQueries({ queryKey: ['inbox', id] });
  const data = inbox.data;
  return (
    <div ref={ref} className="relative">
      <button type="button" className="relative rounded-xl p-2.5 text-slate-600 hover:bg-slate-100" aria-label={t('ux.notifications')} onClick={() => setOpen(!open)}>
        <Bell className="size-5" />
        {!!data?.unread && <span className="absolute top-1 right-1 min-w-4 rounded-full bg-red-600 px-1 text-[10px] leading-4 font-semibold text-white">{data.unread > 99 ? '99+' : data.unread}</span>}
      </button>
      {open && data && (
        <div className="card absolute right-0 z-30 mt-2 w-[min(23rem,calc(100vw-2rem))] p-2">
          <div className="flex items-center justify-between px-2 py-1">
            <b className="text-sm">{t('ux.notifications')}</b>
            <Button variant="link" onClick={() => void api(`/organizations/${id}/notifications/read`, 'POST').then(refresh)}>{t('ux.markRead')}</Button>
          </div>
          <ul className="max-h-80 overflow-y-auto">
            {!data.items.length ? <li><Empty /></li> : data.items.map((n) => (
              <li key={n.id}><Link to={n.link} onClick={() => setOpen(false)} className={`block rounded-lg px-3 py-2 text-sm hover:bg-navy-50 ${n.read ? 'text-slate-500' : 'font-medium'}`}>
                {t(`ntf.${n.kind}` as MessageKey, n.params)}
              </Link></li>
            ))}
          </ul>
          <details className="border-t border-slate-100 px-2 pt-2 text-xs text-slate-500">
            <summary className="cursor-pointer">{t('ux.muted')}</summary>
            <div className="max-h-40 space-y-1 overflow-y-auto py-2">
              {[...new Set([...data.items.map((n) => n.kind), ...data.muted])].map((kind) => (
                <label key={kind} className="flex items-center gap-2">
                  <input type="checkbox" checked={data.muted.includes(kind)} onChange={(e) => void api('/auth/muted-notifications', 'PUT', e.target.checked ? [...data.muted, kind] : data.muted.filter((k) => k !== kind)).then(refresh)} />
                  {t(`ntf.${kind}` as MessageKey, { title: '…', count: '…', date: '…' })}
                </label>
              ))}
            </div>
          </details>
        </div>
      )}
    </div>
  );
}

export function AppLayout() {
  const { me, organization, selectOrganization, can, signOut, reload } = useAuth();
  const { t } = useI18n();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  if (!me) return null;

  const groups = NAV.map((g) => ({ ...g, items: g.items.filter((i) => !i.permission || can(i.permission)) })).filter((g) => g.items.length);
  const extra: Item[] = [
    ...(me.is_platform_admin ? [{ to: '/organizations', key: 'nav.organizations' as MessageKey, icon: Landmark }] : []),
    { to: '/help', key: 'nav.help', icon: BookOpen },
    { to: '/profile', key: 'nav.profile', icon: UserRound },
  ];
  const link = ({ isActive }: { isActive: boolean }) => `flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition ${isActive ? 'bg-navy-600 font-medium text-white shadow-md shadow-navy-600/25' : 'text-slate-600 hover:bg-navy-50 hover:text-navy-700'}`;
  const bottom = [NAV[0].items[0], NAV[1].items[0], NAV[0].items[1], NAV[2].items[0]].filter((i) => !i.permission || can(i.permission));
  const saveLocale = (locale: Locale) => { api('/auth/me', 'PATCH', { locale }).then(reload).catch(() => undefined); };
  const item = ({ to, key, icon: Icon }: Item) => <NavLink key={to} to={to} end={to === '/'} className={link}><Icon className="size-[18px] shrink-0" />{t(key)}</NavLink>;

  return (
    <div className="min-h-screen pb-16 lg:pb-0 lg:pl-64">
      {open && <div className="fixed inset-0 z-30 bg-navy-900/40 lg:hidden" onClick={() => setOpen(false)} />}
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200/70 bg-white p-3 transition-transform lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <Link to="/" className="mb-3 flex items-center gap-2.5 px-2 py-2">
          <span className="rounded-xl bg-gradient-to-br from-navy-500 to-navy-800 p-2 text-white"><HardDrive className="size-5" /></span>
          <span className="text-lg font-bold tracking-tight text-navy-900">GovAsset 360</span>
        </Link>
        <nav className="flex-1 overflow-y-auto pr-1" onClick={() => setOpen(false)}>
          {groups.map((g) => (
            <div key={g.group} className="mb-3">
              <p className="px-3 pb-1 text-[11px] font-semibold tracking-wider text-slate-400 uppercase">{t(g.group)}</p>
              <div className="space-y-0.5">{g.items.map(item)}</div>
            </div>
          ))}
          <div className="space-y-0.5 border-t border-slate-100 pt-3">{extra.map(item)}</div>
        </nav>
        <p className="px-2 pt-3 text-[11px] leading-4 text-slate-400">{t('app.disclaimer')}</p>
      </aside>

      {organization?.is_demo && <div className="no-print bg-amber-300 px-4 py-1 text-center text-xs font-semibold text-amber-950">{t('app.demo')}</div>}
      <header className="sticky top-0 z-20 flex flex-wrap items-center gap-2 border-b border-slate-200/70 bg-white/90 px-4 py-2.5 backdrop-blur">
        <button type="button" className="rounded-xl p-2 hover:bg-slate-100 lg:hidden" aria-label={t('nav.menu')} onClick={() => setOpen(true)}><Menu className="size-5" /></button>
        {organization && can('assets.read') && <GlobalSearch />}
        <div className="ml-auto flex items-center gap-2">
          {organization && me.memberships.length > 1 && (
            <select aria-label={t('common.organization')} className="input w-auto! max-w-[12rem] py-1.5! font-medium" value={organization.organization_id} onChange={(e) => selectOrganization(e.target.value)}>
              {me.memberships.map((m) => <option key={m.organization_id} value={m.organization_id}>{m.organization_name}</option>)}
            </select>
          )}
          {organization && <Notifications />}
          <LanguageSelect onChange={saveLocale} />
          <Link to="/profile" className="hidden items-center gap-2 xl:flex">
            <span className="flex size-9 items-center justify-center rounded-full bg-navy-100 text-sm font-bold text-navy-800">{me.full_name.slice(0, 1)}</span>
            <span><span className="block text-sm leading-4 font-medium">{me.full_name}</span>
              <span className="block text-xs text-slate-500">{me.is_platform_admin ? t('role.platform') : organization?.role_code ? roleName(t, organization.role_code, organization.role_name) : me.email}</span></span>
          </Link>
          <button type="button" className="rounded-xl p-2.5 text-slate-500 hover:bg-slate-100" title={t('nav.logout')} aria-label={t('nav.logout')} onClick={() => void signOut()}><LogOut className="size-4" /></button>
        </div>
      </header>

      <main className="mx-auto max-w-7xl p-4 sm:p-6">
        {/* Remount pages on organization or record change so no state leaks between them. */}
        {organization || me.is_platform_admin ? <div key={`${organization?.organization_id}:${pathname}`}><Outlet /></div> : <Empty />}
      </main>

      <nav className="no-print fixed inset-x-0 bottom-0 z-20 flex justify-around border-t border-slate-200 bg-white lg:hidden">
        {bottom.map(({ to, key, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `flex flex-1 flex-col items-center gap-0.5 py-2 text-[11px] ${isActive ? 'text-navy-600' : 'text-slate-500'}`}>
            <Icon className="size-5" /><span className="max-w-full truncate px-1">{t(key)}</span>
          </NavLink>
        ))}
        <button type="button" className="flex flex-1 flex-col items-center gap-0.5 py-2 text-[11px] text-slate-500" onClick={() => setOpen(true)}><Menu className="size-5" />{t('ux.more')}</button>
      </nav>
    </div>
  );
}

export function roleName(t: (k: MessageKey) => string, code: string, fallback: string | null) {
  const key = `role.${code}` as MessageKey;
  const text = t(key);
  return text === key ? (fallback ?? code) : text;
}
