import { useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import { Alert, Button, Empty, Loading } from '../components/ui';
import { useAuth } from '../hooks/useAuth';
import { useI18n } from '../i18n';
import { useOrgMutation, useOrgQuery } from './useOrgData';

interface PlanRoom { id: string; floor: number; code: string; name: string; assets: number; x: number | null; y: number | null; w: number | null; h: number | null }
type Placed = PlanRoom & { x: number; y: number; w: number; h: number };

const W = 100;
const H = 60;

/** Rooms without a saved position are laid out in a grid, per floor. */
function place(rooms: PlanRoom[]): Placed[] {
  const seen: Record<number, number> = {};
  return rooms.map((r) => {
    const i = (seen[r.floor] = (seen[r.floor] ?? -1) + 1);
    return { ...r, x: r.x ?? 3 + (i % 4) * 24, y: r.y ?? 3 + Math.floor(i / 4) * 20, w: r.w ?? 22, h: r.h ?? 17 };
  });
}

// Darker means more items in the room.
const shade = (assets: number, max: number) => `hsl(221 75% ${94 - (max ? (assets / max) * 42 : 0)}%)`;

function Plan({ rooms, max, editing, selected, onSelect, onChange }: {
  rooms: Placed[]; max: number; editing: boolean; selected: string; onSelect: (id: string) => void; onChange: (room: Placed) => void;
}) {
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ room: Placed; resize: boolean; x: number; y: number } | null>(null);
  const point = (e: React.PointerEvent) => {
    const box = svg.current!.getBoundingClientRect();
    return { x: ((e.clientX - box.left) / box.width) * W, y: ((e.clientY - box.top) / box.height) * H };
  };
  const start = (e: React.PointerEvent, room: Placed, resize: boolean) => {
    onSelect(room.id);
    if (!editing) return;
    e.stopPropagation();
    svg.current!.setPointerCapture(e.pointerId);
    drag.current = { room, resize, ...point(e) };
  };
  const move = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const p = point(e);
    const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, Math.round(v)));
    const dx = p.x - d.x;
    const dy = p.y - d.y;
    onChange(d.resize
      ? { ...d.room, w: clamp(d.room.w + dx, 8, W - d.room.x), h: clamp(d.room.h + dy, 6, H - d.room.y) }
      : { ...d.room, x: clamp(d.room.x + dx, 0, W - d.room.w), y: clamp(d.room.y + dy, 0, H - d.room.h) });
  };
  return (
    <svg ref={svg} viewBox={`0 0 ${W} ${H}`} className="w-full touch-none rounded-xl border border-slate-200 bg-white" onPointerMove={move} onPointerUp={() => { drag.current = null; }}>
      {rooms.map((r) => (
        <g key={r.id} data-room={r.code} className={editing ? 'cursor-move' : 'cursor-pointer'} onPointerDown={(e) => start(e, r, false)}>
          <rect x={r.x} y={r.y} width={r.w} height={r.h} rx={1} fill={shade(r.assets, max)} stroke={selected === r.id ? '#1d3f97' : '#94a3b8'} strokeWidth={selected === r.id ? 0.9 : 0.3} />
          <text x={r.x + 1.5} y={r.y + 4} fontSize={2.8} fontWeight={700} fill="#111c3a">{r.code}</text>
          <text x={r.x + 1.5} y={r.y + 7.5} fontSize={2.1} fill="#475569">{r.name.slice(0, Math.floor(r.w / 1.3))}</text>
          <text x={r.x + r.w - 1.5} y={r.y + r.h - 1.5} fontSize={3} fontWeight={700} textAnchor="end" fill="#1d3f97">{r.assets}</text>
          {editing && <rect x={r.x + r.w - 2.5} y={r.y + r.h - 2.5} width={2.5} height={2.5} fill="#2f62dc" className="cursor-nwse-resize" onPointerDown={(e) => start(e, r, true)} />}
        </g>
      ))}
    </svg>
  );
}

/** Isometric view built from the same room rectangles; floors are stacked. */
function Iso({ rooms, max, selected, onSelect }: { rooms: Placed[]; max: number; selected: string; onSelect: (id: string) => void }) {
  const { t } = useI18n();
  const [angle, setAngle] = useState(35);
  const [gap, setGap] = useState(26);
  const rad = (angle * Math.PI) / 180;
  const project = (x: number, y: number, z: number) => {
    const cx = x - W / 2;
    const cy = y - H / 2;
    return [cx * Math.cos(rad) - cy * Math.sin(rad), (cx * Math.sin(rad) + cy * Math.cos(rad)) * 0.5 - z] as const;
  };
  const path = (points: (readonly [number, number])[]) => points.map((p) => p.join(',')).join(' ');
  const floors = [...new Set(rooms.map((r) => r.floor))].sort((a, b) => a - b);
  const depth = (r: Placed) => (r.x + r.w / 2) * Math.sin(rad) + (r.y + r.h / 2) * Math.cos(rad);
  const top = floors.length * gap + 45;
  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-4 text-xs text-slate-500">
        <label className="flex items-center gap-2">↻<input type="range" min={0} max={80} value={angle} aria-label="rotate" onChange={(e) => setAngle(Number(e.target.value))} /></label>
        <label className="flex items-center gap-2">↕<input type="range" min={10} max={40} value={gap} aria-label="floor gap" onChange={(e) => setGap(Number(e.target.value))} /></label>
      </div>
      <svg viewBox={`-80 ${-top} 160 ${top + 42}`} className="max-h-[34rem] w-full rounded-xl bg-gradient-to-b from-navy-50 to-white">
        {floors.map((floor, level) => {
          const z = level * gap;
          const slab = [project(0, 0, z), project(W, 0, z), project(W, H, z), project(0, H, z)];
          return (
            <g key={floor}>
              <polygon points={path(slab)} fill="#e2e8f0" fillOpacity={0.75} stroke="#94a3b8" strokeWidth={0.3} />
              <text x={-78} y={project(0, H / 2, z)[1]} fontSize={4} fill="#475569">{t('fac.floor', { n: floor })}</text>
              {rooms.filter((r) => r.floor === floor).sort((a, b) => depth(a) - depth(b)).map((r) => {
                const corners = (lift: number) => [project(r.x, r.y, z + lift), project(r.x + r.w, r.y, z + lift), project(r.x + r.w, r.y + r.h, z + lift), project(r.x, r.y + r.h, z + lift)];
                const low = corners(0);
                const high = corners(7);
                const on = selected === r.id;
                const label = project(r.x + r.w / 2, r.y + r.h / 2, z + 7);
                return (
                  <g key={r.id} className="cursor-pointer" onClick={() => onSelect(r.id)}>
                    <polygon points={path([low[3], low[2], high[2], high[3]])} fill="#8ea6d8" />
                    <polygon points={path([low[2], low[1], high[1], high[2]])} fill="#6f8bc4" />
                    <polygon points={path(high)} fill={on ? '#fcd34d' : shade(r.assets, max)} stroke="#1d3f97" strokeWidth={0.25} />
                    <text x={label[0]} y={label[1] + 1} fontSize={3} fontWeight={700} textAnchor="middle" fill="#111c3a">{r.code}</text>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function FloorPlan({ buildingId, mode, selected, onSelect }: { buildingId: string; mode: 'plan' | 'iso'; selected: string; onSelect: (id: string) => void }) {
  const { t } = useI18n();
  const { can } = useAuth();
  const data = useOrgQuery<PlanRoom[]>(`/floor-plan/${buildingId}`);
  const [rooms, setRooms] = useState<Placed[]>([]);
  const [floor, setFloor] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  useEffect(() => { if (data.data && !editing) setRooms(place(data.data)); }, [data.data, editing]);
  const save = useOrgMutation<void>((_, base) => api(`${base}/floor-plan/${buildingId}`, 'PUT', rooms.map(({ id, x, y, w, h }) => ({ id, x, y, w, h }))), () => setEditing(false));
  if (!data.data) return <Loading />;
  if (!data.data.length) return <Empty />;
  const floors = [...new Set(rooms.map((r) => r.floor))].sort((a, b) => a - b);
  const current = floor ?? floors[0];
  const max = Math.max(1, ...rooms.map((r) => r.assets));
  if (mode === 'iso') return <div className="card p-4"><Iso rooms={rooms} max={max} selected={selected} onSelect={onSelect} /></div>;
  return (
    <div className="card space-y-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        {floors.map((f) => <Button key={f} variant={f === current ? 'primary' : 'secondary'} onClick={() => setFloor(f)}>{t('fac.floor', { n: f })}</Button>)}
        <span className="ml-auto flex gap-2">
          {can('locations.manage') && !editing && <Button variant="secondary" onClick={() => setEditing(true)}>{t('fac.editPlan')}</Button>}
          {editing && <>
            <Button variant="secondary" onClick={() => setEditing(false)}>{t('common.cancel')}</Button>
            <Button busy={save.isPending} onClick={() => save.mutate()}>{t('common.save')}</Button>
          </>}
        </span>
      </div>
      {editing && <p className="text-xs text-slate-500">{t('fac.editHint')}</p>}
      <Alert error={save.error} />
      <Plan rooms={rooms.filter((r) => r.floor === current)} max={max} editing={editing} selected={selected} onSelect={onSelect}
        onChange={(room) => setRooms((all) => all.map((r) => (r.id === room.id ? room : r)))} />
      <p className="text-xs text-slate-400">{t('fac.schematic')}</p>
    </div>
  );
}
