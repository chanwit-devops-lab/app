"""create votes"""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE votes (
            voter_id uuid PRIMARY KEY,
            choice text NOT NULL CHECK (choice IN ('dog', 'cat')),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE votes")
