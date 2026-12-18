"""Пользователи, токены, переговорки и брони."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "resources",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("capacity", sa.BigInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("capacity BETWEEN 1 AND 500", name="valid_capacity"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resources_active_id", "resources", ["is_active", "id"], unique=False)
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("is_admin", sa.Boolean(), server_default="false", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "access_tokens",
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("digest"),
    )
    op.create_index(
        op.f("ix_access_tokens_expires_at"), "access_tokens", ["expires_at"], unique=False
    )
    op.create_index(
        op.f("ix_access_tokens_user_id"), "access_tokens", ["user_id"], unique=False
    )
    op.create_table(
        "bookings",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("resource_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("comment", sa.String(length=500), nullable=True),
        sa.Column("calendar_data_stale", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled')", name="valid_status"
        ),
        sa.CheckConstraint("starts_at < ends_at", name="valid_interval"),
        sa.ForeignKeyConstraint(
            ["resource_id"],
            ["resources.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_user_key"),
    )
    op.create_index(
        "ix_bookings_room_start", "bookings", ["resource_id", "starts_at"], unique=False
    )
    op.create_index(
        "ix_bookings_user_created", "bookings", ["user_id", "created_at", "id"], unique=False
    )
    op.create_index(
        "ix_bookings_user_start", "bookings", ["user_id", "starts_at", "id"], unique=False
    )
    op.create_index(
        "ix_bookings_user_status",
        "bookings",
        ["user_id", "status", "starts_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_pending_created",
        "bookings",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
        ALTER TABLE bookings ADD CONSTRAINT no_overlapping_bookings
        EXCLUDE USING gist (
            resource_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        ) WHERE (status <> 'cancelled')
    """)

    # Только демонстрационные учётные записи из задания.
    users = sa.table(
        "users",
        sa.column("username", sa.String),
        sa.column("password_hash", sa.String),
        sa.column("is_admin", sa.Boolean),
    )
    op.bulk_insert(
        users,
        [
            {
                "username": "alice",
                "is_admin": False,
                "password_hash": "$argon2id$v=19$m=65536,t=3,p=4$QNc8xBRts0uMlKjdNso61w$0zkO7p9r99G2mzWnp45cM8+TnUF0nTKiI8c2X0aNcIk",
            },
            {
                "username": "bob",
                "is_admin": False,
                "password_hash": "$argon2id$v=19$m=65536,t=3,p=4$7ISHUoExXn0IShldTDzCug$NKDHLKZOu4s9aXZrTAjreZbuI03ANdU9f7rDi6ihZtU",
            },
            {
                "username": "admin",
                "is_admin": True,
                "password_hash": "$argon2id$v=19$m=65536,t=3,p=4$Ru8XrQowUICLz9ZIhWUAUw$rJwVw+TL7Tm5vS4t4cW9/pARUofoD9gjjCu7amwLo2Q",
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("bookings")
    op.drop_table("access_tokens")
    op.drop_table("users")
    op.drop_table("resources")
