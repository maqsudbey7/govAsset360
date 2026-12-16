import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, query } from '../api/client';
import { useAuth } from '../hooks/useAuth';
import type { Page } from '../types';

export function useOrgUrl() {
  const { organization } = useAuth();
  return organization ? `/organizations/${organization.organization_id}` : null;
}

export function useOrgQuery<T>(path: string, params: Record<string, string | number | boolean | undefined> = {}, enabled = true) {
  const base = useOrgUrl();
  return useQuery({
    queryKey: ['org', base, path, params],
    queryFn: () => api<T>(query(`${base}${path}`, params)),
    enabled: enabled && !!base,
    placeholderData: keepPreviousData,
  });
}

/** Reference lists for dropdowns (first 200 by name). */
export function useOptions<T>(path: string, enabled: boolean) {
  return useOrgQuery<Page<T>>(path, { page_size: 200 }, enabled).data?.items ?? [];
}

export function useOrgMutation<V>(request: (values: V, base: string) => Promise<unknown>, done: () => void) {
  const base = useOrgUrl();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (values: V) => request(values, base!),
    onSuccess: async () => {
      await client.invalidateQueries();
      done();
    },
  });
}
