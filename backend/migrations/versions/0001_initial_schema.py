"""initial schema: identity, tenancy, RBAC and append-only audit

Revision ID: 0001
Revises:
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", sa.Uuid(), nullable=False)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def _org(table: str) -> list:
    return [
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=f"fk_{table}_organization_id_organizations",
            ondelete="RESTRICT",
        ),
    ]


def _fk(table: str, columns: list[str], target: str, ondelete: str | None = None):
    return sa.ForeignKeyConstraint(
        columns,
        [f"{target}.id", f"{target}.organization_id"][: len(columns)],
        name=f"fk_{table}_{'_'.join(columns)}_{target}",
        ondelete=ondelete,
    )


def _dt(name: str, nullable: bool = True, now: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=nullable,
        server_default=sa.func.now() if now else None,
    )


def _index(table: str, *columns: str) -> None:
    op.create_index(f"ix_{table}_{'_'.join(columns)}", table, list(columns))


def upgrade() -> None:
    op.create_table(
        "organizations",
        _id(),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("org_type", sa.String(40), nullable=False),
        sa.Column("registration_number", sa.String(80)),
        sa.Column("tax_id", sa.String(80)),
        sa.Column("address", sa.String(400)),
        sa.Column("phone", sa.String(50)),
        sa.Column("email", sa.String(254)),
        sa.Column("settings", postgresql.JSONB(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_organizations"),
        sa.UniqueConstraint("slug", name="uq_organizations_slug"),
    )

    op.create_table(
        "users",
        _id(),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("locale", sa.String(5), nullable=False),
        sa.Column("is_platform_admin", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("must_change_password", sa.Boolean(), nullable=False),
        sa.Column("failed_login_count", sa.Integer(), nullable=False),
        _dt("locked_until"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    for table, extra in (
        ("branches", [sa.Column("address", sa.String(400))]),
        ("departments", [sa.Column("parent_id", sa.Uuid()), sa.Column("branch_id", sa.Uuid())]),
    ):
        constraints = [
            sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
            sa.UniqueConstraint("organization_id", "code", name=f"uq_{table}_organization_id_code"),
            sa.UniqueConstraint("id", "organization_id", name=f"uq_{table}_id_organization_id"),
        ]
        if table == "departments":
            constraints += [
                _fk(table, ["parent_id", "organization_id"], "departments"),
                _fk(table, ["branch_id", "organization_id"], "branches"),
            ]
        op.create_table(
            table,
            _id(),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("code", sa.String(40), nullable=False),
            *extra,
            sa.Column("is_active", sa.Boolean(), nullable=False),
            *_org(table),
            *_timestamps(),
            *constraints,
        )
        _index(table, "organization_id")
    _index("departments", "parent_id")
    _index("departments", "branch_id")

    op.create_table(
        "roles",
        _id(),
        sa.Column("code", sa.String(60), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        *_org("roles"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_roles"),
        sa.UniqueConstraint("organization_id", "code", name="uq_roles_organization_id_code"),
        sa.UniqueConstraint("id", "organization_id", name="uq_roles_id_organization_id"),
    )
    _index("roles", "organization_id")

    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission", sa.String(80), nullable=False),
        sa.PrimaryKeyConstraint("role_id", "permission", name="pk_role_permissions"),
        _fk("role_permissions", ["role_id"], "roles", ondelete="CASCADE"),
    )

    op.create_table(
        "memberships",
        _id(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid()),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_org("memberships"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_memberships"),
        sa.UniqueConstraint("user_id", "organization_id", name="uq_memberships_user_id_organization_id"),
        _fk("memberships", ["user_id"], "users"),
        _fk("memberships", ["role_id", "organization_id"], "roles"),
        _fk("memberships", ["department_id", "organization_id"], "departments"),
    )
    for column in ("organization_id", "user_id", "role_id", "department_id"):
        _index("memberships", column)

    op.create_table(
        "auth_sessions",
        _id(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        _dt("created_at", nullable=False, now=True),
        _dt("last_used_at", nullable=False, now=True),
        _dt("expires_at", nullable=False),
        _dt("revoked_at"),
        sa.Column("ip_address", sa.String(64)),
        sa.Column("user_agent", sa.String(300)),
        sa.PrimaryKeyConstraint("id", name="pk_auth_sessions"),
        _fk("auth_sessions", ["user_id"], "users", ondelete="CASCADE"),
    )
    _index("auth_sessions", "user_id")

    op.create_table(
        "refresh_tokens",
        _id(),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        _dt("used_at"),
        sa.PrimaryKeyConstraint("id", name="pk_refresh_tokens"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["auth_sessions.id"],
            name="fk_refresh_tokens_session_id_auth_sessions",
            ondelete="CASCADE",
        ),
    )
    _index("refresh_tokens", "session_id")

    op.create_table(
        "password_reset_tokens",
        _id(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        _dt("expires_at", nullable=False),
        _dt("used_at"),
        sa.PrimaryKeyConstraint("id", name="pk_password_reset_tokens"),
        sa.UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
        _fk("password_reset_tokens", ["user_id"], "users", ondelete="CASCADE"),
    )
    _index("password_reset_tokens", "user_id")

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("organization_id", sa.Uuid()),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(60), nullable=False),
        sa.Column("entity_id", sa.String(64)),
        sa.Column("before", postgresql.JSONB()),
        sa.Column("after", postgresql.JSONB()),
        sa.Column("request_meta", postgresql.JSONB()),
        _dt("created_at", nullable=False, now=True),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
    )
    op.create_index("ix_audit_logs_org_time", "audit_logs", ["organization_id", "created_at"])

    op.execute(
        """
        CREATE FUNCTION audit_logs_reject_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only';
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER audit_logs_no_change BEFORE UPDATE OR DELETE ON audit_logs "
        "FOR EACH ROW EXECUTE FUNCTION audit_logs_reject_change()"
    )
    op.execute(
        "CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_reject_change()"
    )


def downgrade() -> None:
    for table in (
        "audit_logs",
        "password_reset_tokens",
        "refresh_tokens",
        "auth_sessions",
        "memberships",
        "role_permissions",
        "roles",
        "departments",
        "branches",
        "users",
        "organizations",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION audit_logs_reject_change()")
