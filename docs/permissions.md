# Roles and permissions (Phase 1 defaults)

Platform Super Admin is a user flag with all permissions in every organization. The other roles are
copied into each new organization and can be edited, except Organization Administrator.
Source of truth: backend/permissions/catalog.py.

Columns: Dash, Org, Dept, Branch, Users, Roles. R = read, M = manage/update.

| Role | Dash | Org | Dept | Branch | Users | Roles |
| --- | --- | --- | --- | --- | --- | --- |
| Organization Administrator | R | RM | RM | RM | RM | RM |
| Director | R | R | R | R | R | R |
| Asset Manager | R | R | R | R | R | - |
| Inventory Officer | R | R | R | R | - | - |
| Department Manager | R | R | R | R | R | - |
| Warehouse Manager | R | R | R | R | - | - |
| Maintenance Engineer | R | R | R | R | - | - |
| Accountant / Financial Viewer | R | R | R | R | - | - |
| Auditor | R | R | R | R | R | R |
| Read Only User | R | R | R | R | - | - |

## Asset permissions (Phase 2)
All roles can view assets, buildings, rooms and employees. In addition:

| Role | Register/edit | Request changes | Approve | Export |
| --- | --- | --- | --- | --- |
| Organization Administrator, Asset Manager | yes | yes | yes | yes |
| Director | - | - | yes | yes |
| Inventory Officer | yes | yes | - | yes |
| Department Manager, Warehouse Manager, Maintenance Engineer | - | yes | - | - |
| Accountant, Auditor | - | - | - | yes |
| Read Only User | - | - | - | - |

Categories, buildings, rooms and employees are managed by the administrator and asset manager.
Nobody can approve their own request. Department Manager is not yet limited to their own department.

Rules: nobody grants or manages permissions they lack; nobody changes their own membership; an
organization keeps at least one active administrator.
