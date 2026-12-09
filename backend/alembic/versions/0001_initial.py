"""Students, classes, attendance, marks, payments, next class, voice notes, bot state.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = [
    "student",
    "voice_note",
    "lesson",
    "attendance",
    "mark",
    "payment",
    "next_class",
    "bot_state",
]
HISTORY = ["lesson", "attendance", "mark", "payment", "next_class"]  # add-only


def _id() -> sa.Column:
    return sa.Column("id", sa.Uuid(), primary_key=True)


def _at(name: str = "created_at") -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False)


def upgrade() -> None:
    op.create_table(
        "student",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("grade", sa.String(40)),
        sa.Column("parent_name", sa.String(120)),
        sa.Column("phone_enc", sa.LargeBinary()),
        sa.Column("phone_hash", sa.String(64)),
        sa.Column("phone_last4", sa.String(4)),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("batch", sa.String(80)),
        sa.Column("fee_per_class", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        _at(),
        sa.CheckConstraint("mode IN ('batch', 'one_to_one')", name="student_mode"),
        sa.CheckConstraint("fee_per_class >= 0", name="student_fee"),
    )
    op.create_index("ix_student_phone_hash", "student", ["phone_hash"])
    op.create_table(
        "voice_note",
        _id(),
        sa.Column("telegram_file_id", sa.String(200), nullable=False),
        sa.Column("transcript", sa.Text()),
        sa.Column("understood", sa.JSON()),
        sa.Column("status", sa.String(20), nullable=False),
        _at(),
    )
    op.create_table(
        "lesson",
        _id(),
        sa.Column("held_on", sa.Date(), nullable=False),
        sa.Column("note_id", sa.Uuid(), sa.ForeignKey("voice_note.id")),
        _at(),
    )
    op.create_index("ix_lesson_held_on", "lesson", ["held_on"])
    op.create_table(
        "attendance",
        _id(),
        sa.Column("lesson_id", sa.Uuid(), sa.ForeignKey("lesson.id"), nullable=False),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("student.id"), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("fee", sa.Integer(), nullable=False),
        sa.Column("replaces_id", sa.Uuid(), sa.ForeignKey("attendance.id")),
        _at(),
        sa.CheckConstraint("status IN ('present', 'absent')", name="attendance_status"),
    )
    op.create_index("ix_attendance_lesson_id", "attendance", ["lesson_id"])
    op.create_index("ix_attendance_student_id", "attendance", ["student_id"])
    op.create_table(
        "mark",
        _id(),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("student.id"), nullable=False),
        sa.Column("taken_on", sa.Date(), nullable=False),
        sa.Column("score", sa.Numeric(6, 2), nullable=False),
        sa.Column("out_of", sa.Numeric(6, 2), nullable=False),
        sa.Column("label", sa.String(120)),
        sa.Column("note_id", sa.Uuid(), sa.ForeignKey("voice_note.id")),
        sa.Column("replaces_id", sa.Uuid(), sa.ForeignKey("mark.id")),
        sa.Column("cancelled", sa.Boolean(), nullable=False),
        _at(),
        sa.CheckConstraint("out_of > 0 AND score >= 0 AND score <= out_of", name="mark_range"),
    )
    op.create_index("ix_mark_student_id", "mark", ["student_id"])
    op.create_table(
        "payment",
        _id(),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("student.id"), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("note", sa.String(200)),
        sa.Column("replaces_id", sa.Uuid(), sa.ForeignKey("payment.id")),
        sa.Column("cancelled", sa.Boolean(), nullable=False),
        _at(),
        sa.CheckConstraint("amount > 0", name="payment_amount"),
    )
    op.create_index("ix_payment_student_id", "payment", ["student_id"])
    op.create_table(
        "next_class",
        _id(),
        sa.Column("student_id", sa.Uuid(), sa.ForeignKey("student.id"), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("note_id", sa.Uuid(), sa.ForeignKey("voice_note.id")),
        _at(),
    )
    op.create_index("ix_next_class_student_id", "next_class", ["student_id"])
    op.create_table(
        "bot_state",
        sa.Column("chat_id", sa.String(40), primary_key=True),
        sa.Column("step", sa.String(40), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        _at("updated_at"),
    )

    if op.get_bind().dialect.name != "postgresql":
        return
    # Supabase's public API (anon / authenticated keys) must never reach this data: only the
    # server, connecting as the database owner, does. RLS with no policies denies them.
    for t in [*TABLES, "alembic_version"]:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON {t} FROM anon, authenticated")
    op.execute("""
        CREATE FUNCTION forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION '% on % is not allowed: add a correcting row instead',
            TG_OP, TG_TABLE_NAME;
        END $$""")
    for t in HISTORY:
        op.execute(
            f"CREATE TRIGGER {t}_add_only BEFORE UPDATE OR DELETE ON {t} "
            "FOR EACH ROW EXECUTE FUNCTION forbid_change()"
        )
        op.execute(
            f"CREATE TRIGGER {t}_no_truncate BEFORE TRUNCATE ON {t} "
            "FOR EACH STATEMENT EXECUTE FUNCTION forbid_change()"
        )


def downgrade() -> None:
    for t in reversed(TABLES):
        op.drop_table(t)
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP FUNCTION IF EXISTS forbid_change()")
