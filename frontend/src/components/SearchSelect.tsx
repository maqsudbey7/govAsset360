import { X } from 'lucide-react';
import { useDeferredValue, useState } from 'react';
import { useOrgQuery } from '../features/useOrgData';
import { useI18n } from '../i18n';
import type { Page } from '../types';

export type RemoteSource = 'assets' | 'employees';
type Row = { id: string; name: string; inventory_number?: string; code?: string };

const label = (r: Row) => (r.inventory_number ? `${r.inventory_number} · ${r.name}` : r.name);

/** Type-to-search picker: works for any registry size because the server does the searching. */
export function SearchSelect({ source, value, onChange, ariaLabel, initialLabel }: {
  source: RemoteSource;
  value: string;
  onChange: (id: string) => void;
  ariaLabel: string;
  initialLabel?: string;
}) {
  const { t } = useI18n();
  const [text, setText] = useState('');
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState('');
  const q = useDeferredValue(text.trim());
  const found = useOrgQuery<Page<Row>>(`/${source}`, { q, page_size: 20 }, open);
  const named = useOrgQuery<Record<string, string>>('/names', { ids: value }, !!value && !picked && !initialLabel);
  const shown = value ? picked || initialLabel || named.data?.[value] || '…' : '';
  return (
    <div className="relative">
      <input type="text" role="combobox" aria-expanded={open} aria-label={ariaLabel} autoComplete="off" className="input pr-8"
        placeholder={t('common.search')} value={open ? text : shown}
        onFocus={() => { setOpen(true); setText(''); }}
        onBlur={() => setOpen(false)}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter') e.preventDefault(); if (e.key === 'Escape') { e.stopPropagation(); setOpen(false); } }} />
      {value && !open && (
        <button type="button" aria-label={t('asset.remove')} className="absolute top-1/2 right-2 -translate-y-1/2 text-slate-400 hover:text-slate-700" onClick={() => { onChange(''); setPicked(''); }}><X className="size-4" /></button>
      )}
      {open && (
        <ul role="listbox" className="absolute z-40 mt-1 max-h-56 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white p-1 shadow-lg">
          {!found.data?.items.length && <li className="px-3 py-2 text-sm text-slate-500">{found.isFetching ? t('common.loading') : t('ux.noResults')}</li>}
          {found.data?.items.map((r) => (
            <li key={r.id} role="option" aria-selected={r.id === value}>
              {/* mousedown fires before the input's blur closes the list */}
              <button type="button" className="block w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-navy-50"
                onMouseDown={(e) => { e.preventDefault(); onChange(r.id); setPicked(label(r)); setOpen(false); }}>{label(r)}</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
