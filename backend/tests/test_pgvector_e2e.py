"""End-to-end integration tests against a live PostgreSQL 16 + pgvector database.

Enabled when RUN_PG_INTEGRATION_TESTS=1 (automatically enabled in GitHub Actions CI).
"""

import os
import uuid
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy import delete, text

from app.core.database import AsyncSessionLocal, engine
from app.main import app
from app.models.chunk import PaperChunk
from app.models.paper import Paper, ScreeningSource, ScreeningStatus
from app.models.user import User
from app.services.rag_service import retrieve_project_chunks

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_PG_INTEGRATION_TESTS") != "1",
    reason="Requires live PostgreSQL + pgvector (set RUN_PG_INTEGRATION_TESTS=1)",
)


def _unit_vec(hot_index: int, dim: int = 1536) -> list[float]:
    vec = [0.0] * dim
    vec[hot_index] = 1.0
    return vec


@pytest.mark.asyncio
async def test_pgvector_extension_and_alembic_tables_exist():
    """Verify pgvector extension and all Alembic-managed tables exist in live PostgreSQL."""
    await engine.dispose()
    try:
        async with AsyncSessionLocal() as db:
            ext_res = await db.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            )
            assert ext_res.scalar_one_or_none() == "vector"

            tbl_res = await db.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public'"
                )
            )
            tables = {row[0] for row in tbl_res.all()}
    finally:
        await engine.dispose()

    expected = {
        "alembic_version",
        "users",
        "research_projects",
        "papers",
        "paper_chunks",
        "paper_claims",
        "conflict_edges",
        "research_gaps",
        "dataset_profiles",
        "analysis_sessions",
        "search_queries",
        "sjr_journals",
        "workspace_messages",
        "llm_usage_logs",
    }
    missing = expected - tables
    assert not missing, f"Missing tables after Alembic upgrade: {missing}"


@pytest.mark.asyncio
async def test_e2e_auth_multi_tenant_isolation_and_pgvector_rag():
    """Verify full register/login/project flow, strict tenant isolation, and pgvector RRF retrieval."""
    await engine.dispose()
    suffix = uuid.uuid4().hex[:8]
    email_a = f"alice_{suffix}@litnexus.test"
    email_b = f"bob_{suffix}@litnexus.test"
    password = "StrongPassword123!"

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Register User A & User B
            reg_a = await client.post(
                "/api/v1/auth/register",
                json={"email": email_a, "password": password, "full_name": "Alice"},
            )
            assert reg_a.status_code == 201, reg_a.text
            token_a = reg_a.json()["access_token"]

            reg_b = await client.post(
                "/api/v1/auth/register",
                json={"email": email_b, "password": password, "full_name": "Bob"},
            )
            assert reg_b.status_code == 201, reg_b.text
            token_b = reg_b.json()["access_token"]

            # 2. User A creates Project A; User B creates Project B
            proj_a_res = await client.post(
                "/api/v1/projects",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "title": "Wearable ECG 1D CNN Review",
                    "domain": "Biomedical AI",
                    "research_question": "How accurate are 1D CNNs on wearable ECG arrhythmia detection?",
                    "inclusion_criteria": ["Single-lead ECG", "1D CNN"],
                    "exclusion_criteria": ["Animal studies"],
                },
            )
            assert proj_a_res.status_code == 201, proj_a_res.text
            project_a_id = uuid.UUID(proj_a_res.json()["id"])

            proj_b_res = await client.post(
                "/api/v1/projects",
                headers={"Authorization": f"Bearer {token_b}"},
                json={
                    "title": "Solar Grid Forecasting",
                    "domain": "Energy",
                    "research_question": "How do transformers perform on solar irradiance forecasting?",
                    "inclusion_criteria": ["Photovoltaic forecasting"],
                    "exclusion_criteria": ["Wind power only"],
                },
            )
            assert proj_b_res.status_code == 201, proj_b_res.text
            project_b_id = uuid.UUID(proj_b_res.json()["id"])

            # 3. Strict Multi-Tenant Isolation checks
            list_b = await client.get(
                "/api/v1/projects",
                headers={"Authorization": f"Bearer {token_b}"},
            )
            assert list_b.status_code == 200
            b_ids = {p["id"] for p in list_b.json()}
            assert str(project_b_id) in b_ids
            assert str(project_a_id) not in b_ids

            forbidden_get = await client.get(
                f"/api/v1/projects/{project_a_id}",
                headers={"Authorization": f"Bearer {token_b}"},
            )
            assert forbidden_get.status_code == 404

        # 4. Insert Papers + pgvector PaperChunks and verify isolated Hybrid RRF retrieval
        async with AsyncSessionLocal() as db:
            paper_a = Paper(
                project_id=project_a_id,
                title="Lightweight 1D CNN for Wearable Single-Lead ECG",
                abstract="Achieves 98.2% F1 on MIT-BIH.",
                year=2025,
                scopus_quartile="Q1",
                screening_status=ScreeningStatus.included,
                screening_source=ScreeningSource.human,
            )
            paper_b = Paper(
                project_id=project_b_id,
                title="Solar Transformer Forecasting",
                abstract="Photovoltaic grid prediction.",
                year=2025,
                scopus_quartile="Q1",
                screening_status=ScreeningStatus.included,
                screening_source=ScreeningSource.human,
            )
            db.add_all([paper_a, paper_b])
            await db.flush()

            chunk_a1 = PaperChunk(
                paper_id=paper_a.id,
                chunk_index=0,
                page_number=4,
                section_title="Results",
                content="Our 1D CNN achieved 98.2% F1 score on single-lead wearable ECG under low noise.",
                embedding=_unit_vec(0),
            )
            chunk_a2 = PaperChunk(
                paper_id=paper_a.id,
                chunk_index=1,
                page_number=6,
                section_title="Discussion",
                content="Battery consumption remained below 12mW during continuous Bluetooth streaming.",
                embedding=_unit_vec(1),
            )
            chunk_b1 = PaperChunk(
                paper_id=paper_b.id,
                chunk_index=0,
                page_number=2,
                section_title="Results",
                content="1D CNN wearable ECG decoy text inside Project B.",
                embedding=_unit_vec(0),
            )
            db.add_all([chunk_a1, chunk_a2, chunk_b1])
            await db.commit()

            with patch(
                "app.services.rag_service.llm_router.embed_texts",
                new=AsyncMock(return_value=[_unit_vec(0)]),
            ):
                retrieved = await retrieve_project_chunks(
                    db,
                    project_id=project_a_id,
                    query="1D CNN wearable ECG F1 score",
                    top_k=2,
                )

            assert len(retrieved) == 2
            assert all(item["paper_id"] == str(paper_a.id) for item in retrieved)
            assert retrieved[0]["page_number"] == 4
            assert "98.2% F1" in retrieved[0]["content"]

            # Cleanup test users (cascades to projects, papers, chunks)
            await db.execute(delete(User).where(User.email.in_([email_a, email_b])))
            await db.commit()
    finally:
        await engine.dispose()
