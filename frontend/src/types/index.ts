import type { Locale } from '../i18n';

export interface Membership { organization_id: string; organization_name: string; is_demo: boolean; role_code: string | null; role_name: string | null; permissions: string[] }
export interface Me { id: string; email: string; full_name: string; locale: Locale; is_platform_admin: boolean; must_change_password: boolean; memberships: Membership[] }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface Organization { id: string; name: string; slug: string; org_type: string; registration_number: string | null; tax_id: string | null; address: string | null; phone: string | null; email: string | null; settings: { default_currency?: string; default_locale?: Locale; timezone?: string; approval_levels?: number }; is_demo: boolean }
export interface Branch { id: string; name: string; code: string; address: string | null; is_active: boolean }
export interface Department { id: string; name: string; code: string; parent_id: string | null; branch_id: string | null; is_active: boolean }
export interface Member { id: string; user_id: string; email: string; full_name: string; role_id: string; role_code: string; role_name: string; department_id: string | null; is_active: boolean }
export interface Role { id: string; code: string; name: string; is_system: boolean; locked: boolean; permissions: string[]; member_count: number }
export interface CountItem { key: string; label: string; count: number }
export interface AssetStats { total: number; values: { currency: string; total: string }[]; without_responsible: number; warranty_expiring: number; pending_requests: number; by_category: CountItem[]; by_status: CountItem[]; by_condition: CountItem[]; by_department: CountItem[]; by_building: CountItem[] }
export interface Category { id: string; name: string; code: string; is_active: boolean }
export interface Building { id: string; name: string; code: string; address: string | null; branch_id: string | null; is_active: boolean }
export interface Room { id: string; building_id: string; floor: number; name: string; code: string; is_active: boolean }
export interface Employee { id: string; code: string; name: string; position: string | null; department_id: string | null; is_active: boolean }
export interface Asset { id: string; inventory_number: string; name: string; category_id: string; category_name: string; description: string | null; manufacturer: string | null; model: string | null; serial_number: string | null; acquisition_date: string | null; acquisition_value: string | null; currency: string; supplier: string | null; warranty_until: string | null; warranty_notes: string | null; condition: string; status: string; department_id: string | null; department_name: string | null; building_id: string | null; building_name: string | null; floor: number | null; room_id: string | null; room_name: string | null; employee_id: string | null; employee_name: string | null; notes: string | null; decommission_started_at: string | null; archived_at: string | null; created_at: string; updated_at: string }
export interface AssetRequest { id: string; asset_id: string; asset_name: string; inventory_number: string; kind: string; target: string | null; reason: string; status: string; requested_by: string; requested_by_name: string; decided_by_name: string | null; decision_note: string | null; created_at: string; decided_at: string | null }
export interface AssetEvent { id: number; kind: string; actor_name: string | null; changes: Record<string, [unknown, unknown]>; note: string | null; created_at: string }
export interface AssetFile { id: string; kind: 'photo' | 'document'; filename: string; content_type: string; size: number; created_at: string }
export interface ImportResult { rows: number; created: number; dry_run: boolean; errors: { row: number; field: string; code: string }[] }
export interface OperationStats { open_maintenance: number | null; overdue_maintenance: number | null; utilization_percent: number | null; not_verified: number | null; inventory_completion_percent: number | null; expenses: { currency: string; total: string }[] | null }
export interface Dashboard { operations: OperationStats; assets: AssetStats | null; departments: number; branches: number; active_members: number; inactive_members: number; members_without_department: number; members_by_role: CountItem[]; members_by_department: CountItem[] }
export interface Session { id: string; created_at: string; last_used_at: string; ip_address: string | null; user_agent: string | null; current: boolean }
