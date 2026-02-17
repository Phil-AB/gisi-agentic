"""add_screening_results_table

Revision ID: a1b2c3d4e5f6
Revises: 827b93be2959
Create Date: 2025-02-16 14:30:00.000000

Adds screening_results table for CV screening persistence with
admin review workflow, version tracking, and audit trail.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID


# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = '827b93be2959'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create ENUM types
    op.execute("CREATE TYPE eligibilitystatus AS ENUM ('eligible', 'not_eligible', 'requires_review')")
    op.execute("CREATE TYPE reviewstatus AS ENUM ('pending', 'approved', 'rejected', 'overridden')")

    # Create screening_results table
    op.create_table(
        'screening_results',
        sa.Column('id', UUID, primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('screening_id', UUID, unique=True, nullable=False, index=True, server_default=sa.text('gen_random_uuid()')),

        # Document reference
        sa.Column('document_id', sa.String(100), nullable=False, index=True),
        sa.Column('document_name', sa.String(255)),
        sa.Column('document_type', sa.String(100)),

        # Course information
        sa.Column('course_id', sa.String(100), nullable=False, index=True),
        sa.Column('course_name', sa.String(255), nullable=False),
        sa.Column('course_code', sa.String(50)),

        # Candidate information
        sa.Column('candidate_name', sa.String(255)),

        # Screening decision
        sa.Column('eligibility', sa.Enum('eligible', 'not_eligible', 'requires_review', name='eligibilitystatus'), nullable=False, index=True),
        sa.Column('overall_score', sa.Float, nullable=False, index=True),

        # Detailed results (JSONB)
        sa.Column('criteria_results', JSONB, nullable=False, server_default='[]'),

        # AI-generated outputs
        sa.Column('summary', sa.Text),
        sa.Column('recommendation', sa.Text),

        # Strengths and gaps
        sa.Column('strengths', JSONB, server_default='[]'),
        sa.Column('gaps', JSONB, server_default='[]'),

        # Version tracking
        sa.Column('criteria_version', sa.String(50)),
        sa.Column('algorithm_version', sa.String(50), server_default='1.0'),

        # Admin review workflow
        sa.Column('review_status', sa.Enum('pending', 'approved', 'rejected', 'overridden', name='reviewstatus'), server_default='pending', index=True),
        sa.Column('reviewed_by', sa.String(100)),
        sa.Column('reviewed_at', sa.DateTime(timezone=True)),
        sa.Column('review_notes', sa.Text),
        sa.Column('overridden_eligibility', sa.Enum('eligible', 'not_eligible', 'requires_review', name='eligibilitystatus')),
        sa.Column('override_reason', sa.Text),

        # Processing metadata
        sa.Column('processing_time_seconds', sa.Float),
        sa.Column('workflow_messages', JSONB, server_default='[]'),

        # LLM metadata
        sa.Column('llm_provider', sa.String(50)),
        sa.Column('llm_model', sa.String(100)),

        # Additional metadata
        sa.Column('additional_metadata', JSONB, server_default='{}'),

        # Timestamps
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('NOW()'), index=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('NOW()')),
    )

    # Indexes for performance and querying
    # Composite index for document + course lookups
    op.create_index(
        'idx_screening_document_course',
        'screening_results',
        ['document_id', 'course_id'],
    )

    # Index for filtering by eligibility and date
    op.create_index(
        'idx_screening_eligibility_created',
        'screening_results',
        ['eligibility', 'created_at'],
    )

    # Index for admin review queue
    op.create_index(
        'idx_screening_review_status_created',
        'screening_results',
        ['review_status', 'created_at'],
    )

    # GIN index for JSONB querying
    op.create_index(
        'idx_screening_criteria_results_gin',
        'screening_results',
        ['criteria_results'],
        postgresql_using='gin'
    )

    # Index for score-based analytics
    op.create_index(
        'idx_screening_score_created',
        'screening_results',
        ['overall_score', 'created_at'],
    )

    # Comment on table
    op.execute("""
        COMMENT ON TABLE screening_results IS
        'CV screening results with admin review workflow and audit trail'
    """)


def downgrade() -> None:
    # Drop indexes
    op.drop_index('idx_screening_score_created', table_name='screening_results')
    op.drop_index('idx_screening_criteria_results_gin', table_name='screening_results')
    op.drop_index('idx_screening_review_status_created', table_name='screening_results')
    op.drop_index('idx_screening_eligibility_created', table_name='screening_results')
    op.drop_index('idx_screening_document_course', table_name='screening_results')

    # Drop table
    op.drop_table('screening_results')

    # Drop ENUM types
    op.execute('DROP TYPE IF EXISTS reviewstatus')
    op.execute('DROP TYPE IF EXISTS eligibilitystatus')
