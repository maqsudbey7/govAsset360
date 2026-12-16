import { useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import * as client from '../api/client';
import { useI18n } from '../i18n';
import type { Me, Membership } from '../types';

interface Auth {
  me: Me | null;
  ready: boolean;
  organization: Membership | null;
  selectOrganization: (id: string) => void;
  can: (permission: string) => boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  reload: () => Promise<void>;
}

const Context = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  const [orgId, setOrgId] = useState(() => localStorage.getItem('govasset.org'));
  const queryClient = useQueryClient();
  const { setLocale } = useI18n();

  const clear = useCallback(() => { setMe(null); queryClient.clear(); }, [queryClient]);
  const reload = useCallback(async () => {
    const user = await client.api<Me>('/auth/me');
    setMe(user);
    setLocale(user.locale);
  }, [setLocale]);

  useEffect(() => {
    client.setSessionLostHandler(clear);
    client.refresh()
      .then((ok) => (ok ? reload() : undefined))
      .catch(() => undefined)
      .finally(() => setReady(true));
  }, [clear, reload]);

  // The selection is only a preference; the server re-checks membership on every request.
  const organization = me?.memberships.find((m) => m.organization_id === orgId) ?? me?.memberships[0] ?? null;

  const value: Auth = {
    me,
    ready,
    organization,
    selectOrganization: (id) => { localStorage.setItem('govasset.org', id); setOrgId(id); },
    can: (permission) => organization?.permissions.includes(permission) ?? false,
    signIn: async (email, password) => { await client.login(email, password); queryClient.clear(); await reload(); },
    signOut: async () => { await client.logout(); clear(); },
    reload,
  };
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useAuth() {
  const value = useContext(Context);
  if (!value) throw new Error('AuthProvider is missing');
  return value;
}
