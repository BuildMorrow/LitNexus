"""Idempotent demo seed script for live PostgreSQL + pgvector evaluations.

Usage (inside backend/):
    python -m scripts.seed_demo
"""

import asyncio
import uuid

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, init_db
from app.core.security import hash_password
from app.models.chunk import PaperChunk
from app.models.conflict import ConflictEdge, EdgeRelationType, PaperClaim, ResearchGap
from app.models.dataset import DatasetProfile
from app.models.paper import Paper, ScreeningSource, ScreeningStatus
from app.models.project import ResearchProject
from app.models.user import User
from app.services.data_profiler import data_profiler

DEMO_EMAIL = "demo@litnexus.ai"
DEMO_PASSWORD = "LitNexusDemo2026!"
DEMO_PROJECT_TITLE = "Arrhythmia Detection on Wearable ECG (Live DB Demo)"


async def seed_demo_data() -> None:
    await init_db()
    async with AsyncSessionLocal() as db:
        user_res = await db.execute(select(User).where(User.email == DEMO_EMAIL))
        user = user_res.scalar_one_or_none()
        if not user:
            user = User(
                id=uuid.uuid4(),
                email=DEMO_EMAIL,
                hashed_password=hash_password(DEMO_PASSWORD),
                full_name="Dr. LitNexus Demo",
            )
            db.add(user)
            await db.flush()

        proj_res = await db.execute(
            select(ResearchProject).where(
                ResearchProject.owner_id == user.id,
                ResearchProject.title == DEMO_PROJECT_TITLE,
            )
        )
        project = proj_res.scalar_one_or_none()
        if project:
            print(f"[seed_demo] Demo project already exists ({project.id}) for {DEMO_EMAIL}.")
            return

        project = ResearchProject(
            id=uuid.uuid4(),
            owner_id=user.id,
            title=DEMO_PROJECT_TITLE,
            domain="Biomedical AI",
            research_question=(
                "How do lightweight 1D CNNs compare against 2D spectrogram CNNs on "
                "wearable single-lead ECG arrhythmia classification under motion artifacts?"
            ),
            pico_framework={
                "P": "Adults wearing single-lead ambulatory ECG patches",
                "I": "Lightweight 1D Convolutional Neural Networks",
                "C": "2D Spectrogram CNNs and Transformer baselines",
                "O": "F1-score, sensitivity, and edge inference latency",
            },
            inclusion_criteria=[
                "Evaluates 1D CNN on single-lead wearable ECG",
                "Reports quantitative F1-score or sensitivity",
            ],
            exclusion_criteria=[
                "Animal ECG recordings",
                "Pure survey articles without empirical benchmark",
            ],
        )
        db.add(project)
        await db.flush()

        p1 = Paper(
            project_id=project.id,
            doi="10.1109/TBME.2025.1001",
            title="Ultra-Light 1D CNN for Real-Time Atrial Fibrillation Detection on Wrist ECG",
            authors=["Chen, L.", "Patel, R."],
            journal="IEEE Transactions on Biomedical Engineering",
            year=2025,
            scopus_quartile="Q1",
            citation_count=42,
            abstract=(
                "Evaluated on 1,240 ambulatory recordings, our 1D depthwise CNN achieves 97.4% F1 "
                "at 4.2ms latency, outperforming 2D STFT-CNN under clean resting conditions."
            ),
            screening_status=ScreeningStatus.included,
            screening_source=ScreeningSource.human,
            al_inclusion_prob=0.96,
            al_uncertainty_score=0.08,
            screening_rationale={"hitl_approved": True, "grounding_score": 1.0},
        )
        p2 = Paper(
            project_id=project.id,
            doi="10.1016/j.bspc.2024.2009",
            title="Motion Artifact Robustness: 2D Wavelet CNN vs 1D Raw Signal Networks",
            authors=["Nguyen, H.", "Kowalski, M."],
            journal="Biomedical Signal Processing and Control",
            year=2024,
            scopus_quartile="Q1",
            citation_count=31,
            abstract=(
                "Under vigorous walking motion artifacts (SNR < 10dB), raw 1D CNN drops to 78.1% F1 "
                "whereas 2D CWT spectrogram CNN retains 91.3% F1."
            ),
            screening_status=ScreeningStatus.included,
            screening_source=ScreeningSource.human,
            al_inclusion_prob=0.94,
            al_uncertainty_score=0.12,
            screening_rationale={"hitl_approved": True, "grounding_score": 1.0},
        )
        p3 = Paper(
            project_id=project.id,
            doi="10.1038/s41746-024-0991",
            title="Edge Quantized ECG Transformers for Home Telemetry",
            authors=["Alvarez, S."],
            journal="npj Digital Medicine",
            year=2024,
            scopus_quartile="Q1",
            citation_count=28,
            abstract=(
                "INT8 quantized hybrid CNN-Transformer models bridge resting accuracy and motion "
                "robustness across heterogeneous wearable patches."
            ),
            screening_status=ScreeningStatus.included,
            screening_source=ScreeningSource.llm,
            al_inclusion_prob=0.81,
            al_uncertainty_score=0.38,
            screening_rationale={
                "evidence_quote": "INT8 quantized hybrid CNN-Transformer models bridge resting accuracy",
                "grounding_score": 1.0,
            },
        )
        p4 = Paper(
            project_id=project.id,
            title="Automated Arrhythmia Screening in Canine Telemetry Units",
            authors=["Miller, T."],
            journal="Veterinary Cardiology",
            year=2023,
            scopus_quartile="Q2",
            citation_count=9,
            abstract="Canine Holter ECG recordings classified with 1D CNN.",
            screening_status=ScreeningStatus.excluded,
            screening_source=ScreeningSource.active_learning,
            al_inclusion_prob=0.09,
            al_uncertainty_score=0.18,
        )
        p5 = Paper(
            project_id=project.id,
            title="Self-Supervised Contrastive Pretraining for Ambulatory PPG and ECG",
            authors=["Okafor, C."],
            journal="IEEE JBHI",
            year=2025,
            scopus_quartile="Q1",
            citation_count=17,
            abstract="Pretrains 1D encoder on unlabeled multi-modal wrist signals before ECG fine-tuning.",
            screening_status=ScreeningStatus.uncertain,
            screening_source=ScreeningSource.active_learning,
            al_inclusion_prob=0.53,
            al_uncertainty_score=0.94,
        )
        db.add_all([p1, p2, p3, p4, p5])
        await db.flush()

        db.add_all(
            [
                PaperChunk(
                    paper_id=p1.id,
                    chunk_index=0,
                    page_number=5,
                    section_title="Results",
                    content=p1.abstract or "",
                ),
                PaperChunk(
                    paper_id=p2.id,
                    chunk_index=0,
                    page_number=7,
                    section_title="Experiments",
                    content=p2.abstract or "",
                ),
            ]
        )

        c1 = PaperClaim(
            paper_id=p1.id,
            claim_text="1D depthwise CNN outperforms 2D STFT-CNN on ambulatory AFib detection (97.4% F1).",
            methodology="1D Depthwise Separable CNN",
            dataset="MIT-BIH + Resting Wrist Cohort",
            metric_summary="F1 = 97.4%, Latency = 4.2ms",
            assumptions=["Resting or low-motion recording conditions"],
            evidence_quote="our 1D depthwise CNN achieves 97.4% F1 at 4.2ms latency",
            page_number=5,
            section_title="Results",
        )
        c2 = PaperClaim(
            paper_id=p2.id,
            claim_text="2D CWT spectrogram CNN substantially outperforms raw 1D CNN under motion noise.",
            methodology="2D CWT Spectrogram CNN",
            dataset="Vigorous Motion Wearable Cohort (SNR < 10dB)",
            metric_summary="2D F1 = 91.3% vs 1D F1 = 78.1%",
            assumptions=["High motion artifacts (SNR < 10dB)"],
            evidence_quote="raw 1D CNN drops to 78.1% F1 whereas 2D CWT spectrogram CNN retains 91.3% F1",
            page_number=7,
            section_title="Experiments",
        )
        db.add_all([c1, c2])
        await db.flush()

        db.add(
            ConflictEdge(
                project_id=project.id,
                source_claim_id=c1.id,
                target_claim_id=c2.id,
                relation_type=EdgeRelationType.assumption_mismatch,
                confidence=0.93,
                debate_summary=(
                    "Chen (2025) reports 1D CNN superiority at 97.4% F1, whereas Nguyen (2024) "
                    "shows 1D CNN degrades to 78.1% under SNR < 10dB motion artifacts."
                ),
                root_cause_hypothesis=(
                    "Evaluation regime mismatch: resting/low-noise vs vigorous motion SNR < 10dB."
                ),
            )
        )
        db.add(
            ResearchGap(
                project_id=project.id,
                title="Noise-Adaptive 1D/2D Hybrid Routing for Motion-Heavy Wearable ECG",
                description=(
                    "Current benchmarks evaluate 1D and 2D ECG architectures on disjoint SNR regimes."
                ),
                suggested_direction=(
                    "Design an SNR-gated routing layer combining 1D CNN efficiency at rest with "
                    "2D wavelet fallback during motion spikes."
                ),
                novelty_score=0.89,
            )
        )

        csv_sample = (
            "patient_id,age,wearable_snr,f1_score,noise_level\n"
            "p_01,45,18.5,0.98,low\n"
            "p_02,52,14.2,0.94,medium\n"
            "p_03,61,9.8,0.86,high\n"
            "p_04,39,21.0,0.99,low\n"
            "p_05,71,8.5,0.81,high\n"
            "p_06,58,16.0,0.95,medium\n"
        )
        rows, cols, meta, missing, preview = data_profiler.parse_and_profile_csv(csv_sample)
        db.add(
            DatasetProfile(
                project_id=project.id,
                dataset_name="Wearable_Cohort_Pilot_N6.csv",
                description="Seeded pilot wearable ECG cohort",
                row_count=rows,
                column_count=cols,
                columns_metadata=[c.model_dump() for c in meta],
                missing_value_summary=missing,
                sample_preview=preview,
                raw_csv_text=csv_sample,
            )
        )

        await db.commit()
        print(
            f"[seed_demo] Seeded demo user ({DEMO_EMAIL} / {DEMO_PASSWORD}) "
            f"and project '{DEMO_PROJECT_TITLE}' ({project.id})."
        )


if __name__ == "__main__":
    asyncio.run(seed_demo_data())
