"""Owner-scoped chat checkpoints and message receipts."""
from alembic import op

revision = "0005_genie"
down_revision = "0004_orders"


def upgrade():
    op.execute("""
        CREATE TABLE conversations (
            id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            state jsonb NOT NULL DEFAULT '{}', updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (user_id, id)
        );
        CREATE TABLE chat_messages (
            user_id uuid NOT NULL, conversation_id uuid NOT NULL, message_id uuid NOT NULL,
            digest text NOT NULL, events jsonb, created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(user_id, message_id),
            FOREIGN KEY(user_id, conversation_id) REFERENCES conversations(user_id,id) ON DELETE CASCADE
        );
        CREATE INDEX chat_by_conversation ON chat_messages(conversation_id, created_at);
    """)


def downgrade():
    op.execute("DROP TABLE chat_messages, conversations")
