# Roles and permissions (defaults)

Organizations may edit every role except Organization Administrator. The Platform Super Admin is a user
flag with all permissions. Department Manager is limited to their own department in the asset registry,
search and dashboard (not yet in maintenance or reports). Nobody approves their own request.

| Permission | Organization Administrator | Director | Asset Manager | Inventory Officer | Department Manager | Warehouse Manager | Maintenance Engineer | Accountant / Financial Viewer | Auditor | Read Only User |
|---|---|---|---|---|---|---|---|---|---|---|
| dashboard.read | x | x | x | x | x | x | x | x | x | x |
| organization.read | x | x | x | x | x | x | x | x | x | x |
| organization.update | x |  |  |  |  |  |  |  |  |  |
| departments.read | x | x | x | x | x | x | x | x | x | x |
| departments.manage | x |  |  |  |  |  |  |  |  |  |
| branches.read | x | x | x | x | x | x | x | x | x | x |
| branches.manage | x |  |  |  |  |  |  |  |  |  |
| users.read | x | x | x |  | x |  |  |  | x |  |
| users.manage | x |  |  |  |  |  |  |  |  |  |
| roles.read | x | x |  |  |  |  |  |  | x |  |
| roles.manage | x |  |  |  |  |  |  |  |  |  |
| assets.read | x | x | x | x | x | x | x | x | x | x |
| assets.manage | x |  | x | x |  |  |  |  |  |  |
| assets.export | x | x | x | x |  |  |  | x | x |  |
| assets.request | x |  | x | x | x | x | x |  |  |  |
| assets.approve | x | x | x |  |  |  |  |  |  |  |
| categories.manage | x |  | x |  |  |  |  |  |  |  |
| locations.read | x | x | x | x | x | x | x | x | x | x |
| locations.manage | x |  | x |  |  |  |  |  |  |  |
| employees.read | x | x | x | x | x | x | x | x | x | x |
| employees.manage | x |  | x |  |  |  |  |  |  |  |
| inventory.read | x | x | x | x | x | x | x |  | x | x |
| inventory.manage | x |  | x | x |  |  |  |  |  |  |
| inventory.scan | x |  | x | x | x |  |  |  |  |  |
| inventory.approve | x | x | x |  |  |  |  |  |  |  |
| maintenance.read | x | x | x | x | x | x | x | x | x | x |
| maintenance.report | x | x | x | x | x | x | x |  |  |  |
| maintenance.manage | x |  | x |  |  |  | x |  |  |  |
| maintenance.verify | x | x | x |  |  |  |  |  |  |  |
| warehouse.read | x | x | x |  |  | x | x | x | x |  |
| warehouse.manage | x |  |  |  |  | x |  |  |  |  |
| vehicles.read | x | x | x |  |  |  | x | x | x |  |
| vehicles.manage | x |  | x |  |  |  |  |  |  |  |
| contracts.read | x | x | x |  |  |  |  | x | x |  |
| contracts.manage | x |  | x |  |  |  |  |  |  |  |
| contracts.approve | x | x |  |  |  |  |  |  |  |  |
| expenses.read | x | x | x |  |  |  |  | x | x |  |
| expenses.manage | x |  | x |  |  |  |  | x |  |  |
| valuation.read | x | x | x |  |  |  |  | x | x |  |
| valuation.manage | x |  |  |  |  |  |  | x |  |  |
| reports.read | x | x | x | x |  | x |  | x | x |  |
| audit.read | x | x |  |  |  |  |  |  | x |  |
| demo.reset | x |  |  |  |  |  |  |  |  |  |
