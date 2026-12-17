# Database schema

Generated from backend/models. Migrations: backend/migrations/versions.

## asset_events

id, organization_id, asset_id, kind, actor_id, changes, note, created_at

## audit_logs

id, organization_id, actor_id, action, entity_type, entity_id, before, after, request_meta, created_at

## organizations

name, slug, org_type, registration_number, tax_id, address, phone, email, settings, is_demo, is_active, id, created_at, updated_at

## users

email, full_name, password_hash, locale, muted_notifications, is_platform_admin, is_active, must_change_password, failed_login_count, locked_until, id, created_at, updated_at

## asset_categories

name, code, is_active, id, created_at, updated_at, organization_id
References: organizations

## attachments

entity_type, entity_id, label, filename, content_type, size, storage_key, uploaded_by, id, created_at, updated_at, organization_id
References: organizations, users

## auth_sessions

user_id, created_at, last_used_at, expires_at, revoked_at, ip_address, user_agent, id
References: users

## branches

name, code, address, is_active, id, created_at, updated_at, organization_id
References: organizations

## notifications

id, organization_id, user_id, kind, params, link, dedupe_key, read_at, created_at
References: organizations, users

## password_reset_tokens

user_id, token_hash, expires_at, used_at, id
References: users

## roles

code, name, is_system, id, created_at, updated_at, organization_id
References: organizations

## stock_items

code, name, group_name, unit, min_level, supplier, is_active, id, created_at, updated_at, organization_id
References: organizations

## buildings

name, code, address, latitude, longitude, total_area, branch_id, is_active, id, created_at, updated_at, organization_id
References: branches, organizations

## departments

name, code, parent_id, branch_id, is_active, id, created_at, updated_at, organization_id
References: branches, departments, organizations

## depreciation_rules

category_id, method, useful_life_months, residual_percent, annual_rate_percent, id, created_at, updated_at, organization_id
References: asset_categories, organizations

## refresh_tokens

session_id, token_hash, used_at, id
References: auth_sessions

## role_permissions

role_id, permission
References: roles

## employees

code, name, position, department_id, is_active, id, created_at, updated_at, organization_id
References: departments, organizations

## inventory_sessions

name, department_id, building_id, assigned_to, due_date, status, created_by, approved_by, approved_at, id, created_at, updated_at, organization_id
References: buildings, departments, organizations, users

## memberships

user_id, role_id, department_id, is_active, id, created_at, updated_at, organization_id
References: departments, organizations, roles, users

## rooms

building_id, floor, name, code, area, room_type, plan_x, plan_y, plan_w, plan_h, is_active, id, created_at, updated_at, organization_id
References: buildings, organizations

## warehouses

code, name, building_id, is_active, id, created_at, updated_at, organization_id
References: buildings, organizations

## assets

inventory_number, name, category_id, description, manufacturer, model, serial_number, acquisition_date, acquisition_value, currency, supplier, warranty_until, warranty_notes, condition, status, department_id, room_id, employee_id, notes, decommission_started_at, archived_at, id, created_at, updated_at, organization_id
References: asset_categories, departments, employees, organizations, rooms

## stock_balances

item_id, warehouse_id, quantity, id, created_at, updated_at, organization_id
References: organizations, stock_items, warehouses

## asset_files

asset_id, kind, filename, content_type, size, sha256, storage_key, uploaded_by, archived_at, id, created_at, updated_at, organization_id
References: assets, organizations, users

## asset_requests

asset_id, kind, payload, reason, status, previous_status, approvals, requested_by, decided_by, decided_at, decision_note, id, created_at, updated_at, organization_id
References: assets, organizations, users

## contracts

number, contract_type, provider, start_date, end_date, amount, currency, scope, asset_id, status, created_by, approved_by, id, created_at, updated_at, organization_id
References: assets, organizations, users

## inventory_items

session_id, asset_id, expected_room_id, expected_condition, actual_room_id, actual_condition, result, note, scanned_at, scanned_by, id, created_at, updated_at, organization_id
References: assets, inventory_sessions, organizations, rooms, users

## maintenance_requests

asset_id, title, description, priority, status, reported_by, assignee_id, provider, deadline, labor_cost, service_cost, completion_note, completed_at, previous_asset_status, id, created_at, updated_at, organization_id
References: assets, organizations, users

## maintenance_schedules

asset_id, title, interval_days, next_due, is_active, id, created_at, updated_at, organization_id
References: assets, organizations

## valuations

asset_id, on_date, value, reason, actor_id, id, created_at, updated_at, organization_id
References: assets, organizations, users

## vehicles

asset_id, plate, vehicle_type, vin, driver_id, mileage, insurance_until, inspection_until, is_active, id, created_at, updated_at, organization_id
References: assets, employees, organizations

## expenses

asset_id, contract_id, maintenance_id, kind, amount, currency, on_date, description, exported_at, id, created_at, updated_at, organization_id
References: assets, contracts, maintenance_requests, organizations

## fuel_records

vehicle_id, on_date, litres, cost, mileage, id, created_at, updated_at, organization_id
References: organizations, vehicles

## maintenance_logs

request_id, actor_id, status, note, id, created_at, updated_at, organization_id
References: maintenance_requests, organizations, users

## stock_movements

item_id, warehouse_id, kind, quantity, unit_cost, maintenance_id, note, actor_id, id, created_at, updated_at, organization_id
References: maintenance_requests, organizations, stock_items, users, warehouses
