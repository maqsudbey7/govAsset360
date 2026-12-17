import { lazy, Suspense, type ReactNode } from 'react';
import { Navigate, Route, Routes } from 'react-router';
import { Empty, Loading } from '../components/ui';
import { useAuth } from '../hooks/useAuth';
import { useI18n } from '../i18n';
import { AppLayout } from '../layouts/AppLayout';
import { ApprovalsPage } from '../pages/ApprovalsPage';
import { AssetPage } from '../pages/AssetPage';
import { AssetsPage } from '../pages/AssetsPage';
import { CategoriesPage, EmployeesPage, LocationsPage } from '../pages/RegistryPages';
import { AuditPage, FacilitiesPage, ReportsPage } from '../pages/ControlPages';
import { ContractsPage, ExpensesPage, HelpPage, IntegrationsPage, ValuationPage, VehiclesPage, WarehousePage } from '../pages/OperationPages';
import { InventoryDetailPage, InventoryPage, MaintenancePage, ScanPage, WorkDetailPage } from '../pages/WorkPages';
import { RolesPage, UsersPage } from '../pages/AccessPages';
import { ForcedPasswordPage, ForgotPasswordPage, LoginPage, ResetPasswordPage } from '../pages/AuthPages';
import { OrganizationPage, OrganizationsPage } from '../pages/OrganizationPages';
import { ProfilePage } from '../pages/ProfilePage';
import { BranchesPage, DepartmentsPage } from '../pages/StructurePages';

// Charts are heavy; load them only when the dashboard opens.
const DashboardPage = lazy(() => import('../pages/DashboardPage').then((m) => ({ default: m.DashboardPage })));

/** UX only: the API enforces every permission independently. */
function Guard({ permission, children }: { permission: string; children: ReactNode }) {
  const { can } = useAuth();
  const { t } = useI18n();
  return can(permission) ? children : <Empty text={t('errors.forbidden')} />;
}

export function AppRoutes() {
  const { me, ready } = useAuth();
  const { t } = useI18n();
  if (!ready) return <Loading />;
  return (
    <Routes>
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      {!me ? <>
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="*" element={<LoginPage />} />
      </> : me.must_change_password ? (
        <Route path="*" element={<ForcedPasswordPage />} />
      ) : (
        <Route element={<AppLayout />}>
          <Route index element={<Guard permission="dashboard.read"><Suspense fallback={<Loading />}><DashboardPage /></Suspense></Guard>} />
          <Route path="assets" element={<Guard permission="assets.read"><AssetsPage /></Guard>} />
          <Route path="assets/:id" element={<Guard permission="assets.read"><AssetPage /></Guard>} />
          <Route path="approvals" element={<Guard permission="assets.read"><ApprovalsPage /></Guard>} />
          <Route path="employees" element={<Guard permission="employees.read"><EmployeesPage /></Guard>} />
          <Route path="locations" element={<Guard permission="locations.read"><LocationsPage /></Guard>} />
          <Route path="categories" element={<Guard permission="categories.manage"><CategoriesPage /></Guard>} />
          <Route path="scan" element={<Guard permission="assets.read"><ScanPage /></Guard>} />
          <Route path="inventory" element={<Guard permission="inventory.read"><InventoryPage /></Guard>} />
          <Route path="inventory/:id" element={<Guard permission="inventory.read"><InventoryDetailPage /></Guard>} />
          <Route path="maintenance" element={<Guard permission="maintenance.read"><MaintenancePage /></Guard>} />
          <Route path="maintenance/:id" element={<Guard permission="maintenance.read"><WorkDetailPage /></Guard>} />
          <Route path="warehouse" element={<Guard permission="warehouse.read"><WarehousePage /></Guard>} />
          <Route path="vehicles" element={<Guard permission="vehicles.read"><VehiclesPage /></Guard>} />
          <Route path="contracts" element={<Guard permission="contracts.read"><ContractsPage /></Guard>} />
          <Route path="expenses" element={<Guard permission="expenses.read"><ExpensesPage /></Guard>} />
          <Route path="valuation" element={<Guard permission="valuation.read"><ValuationPage /></Guard>} />
          <Route path="facilities" element={<Guard permission="locations.read"><FacilitiesPage /></Guard>} />
          <Route path="reports" element={<Guard permission="reports.read"><ReportsPage /></Guard>} />
          <Route path="audit" element={<Guard permission="audit.read"><AuditPage /></Guard>} />
          <Route path="integrations" element={<Guard permission="organization.read"><IntegrationsPage /></Guard>} />
          <Route path="help" element={<HelpPage />} />
          <Route path="organization" element={<Guard permission="organization.read"><OrganizationPage /></Guard>} />
          <Route path="departments" element={<Guard permission="departments.read"><DepartmentsPage /></Guard>} />
          <Route path="branches" element={<Guard permission="branches.read"><BranchesPage /></Guard>} />
          <Route path="users" element={<Guard permission="users.read"><UsersPage /></Guard>} />
          <Route path="roles" element={<Guard permission="roles.read"><RolesPage /></Guard>} />
          <Route path="organizations" element={me.is_platform_admin ? <OrganizationsPage /> : <Navigate to="/" replace />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="forgot-password" element={<Navigate to="/" replace />} />
          <Route path="*" element={<Empty text={t('errors.not_found')} />} />
        </Route>
      )}
    </Routes>
  );
}
