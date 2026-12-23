"""Shared group order rooms and dish suggestions."""
from alembic import op

revision = "0006_groups"
down_revision = "0005_genie"


def upgrade():
    op.execute("""
        CREATE TABLE group_rooms (
            id uuid PRIMARY KEY,
            host_user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            status text NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','CLOSED')),
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE group_members (
            room_id uuid NOT NULL REFERENCES group_rooms ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            joined_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (room_id, user_id)
        );
        CREATE TABLE group_suggestions (
            id uuid PRIMARY KEY,
            room_id uuid NOT NULL REFERENCES group_rooms ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            dish_id uuid NOT NULL REFERENCES dishes,
            quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
            status text NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','ADDED','DECLINED')),
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX group_suggestions_by_room ON group_suggestions(room_id, created_at);
    """)


def downgrade():
    op.execute("DROP TABLE group_suggestions, group_members, group_rooms")
