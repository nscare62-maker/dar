"""Database initialization & demo account seeding (for local dev when Firebase Auth is not set)."""

import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import Profile
from app.ml.detector import detector_singleton
from app.ml.trainer import train_detector_from_db
from app.simulation.engine import get_or_create_sim_settings, seed_simulation_history


DEMO_ACCOUNTS = [
    (
        uuid.UUID("00000000-0000-4000-8000-000000000001"),
        "admin@gridguard.ai",
        "Dr. Elena Vance (Grid Admin)",
        "Admin",
        "Grid Security & Control",
        "GridGuardAdmin!2026",
    ),
    (
        uuid.UUID("00000000-0000-4000-8000-000000000002"),
        "operator@gridguard.ai",
        "Marcus Chen (Control Operator)",
        "Operator",
        "Substation Dispatch",
        "GridGuardOper!2026",
    ),
    (
        uuid.UUID("00000000-0000-4000-8000-000000000003"),
        "inspector@gridguard.ai",
        "Kavita Rao (Field Inspector)",
        "Inspector",
        "Field Revenue Assurance",
        "GridGuardInsp!2026",
    ),
    (
        uuid.UUID("00000000-0000-4000-8000-000000000004"),
        "viewer@gridguard.ai",
        "Audit Viewer",
        "Viewer",
        "Regulatory Compliance",
        "GridGuardView!2026",
    ),
]


async def bootstrap_application_data(db: AsyncSession) -> None:
    """Ensure simulation settings, dev accounts (if local auth allowed), simulation history, and initial ML model."""
    settings = get_settings()
    await get_or_create_sim_settings(db)

    if settings.ALLOW_LOCAL_DEMO_AUTH:
        for uid, email, name, role, dept, raw_pw in DEMO_ACCOUNTS:
            existing = (await db.execute(select(Profile).where(Profile.email == email))).scalar_one_or_none()
            if existing is None:
                db.add(
                    Profile(
                        id=uid,
                        email=email,
                        full_name=name,
                        role=role,
                        department=dept,
                        is_active=True,
                        local_password_hash=hash_password(raw_pw),
                    )
                )
        await db.commit()

    # Seed simulation topology & 48h history (strictly tagged data_source='simulation')
    await seed_simulation_history(db, hours_back=48)

    # Train IsolationForest model if not yet persisted and sufficient simulation data exists
    if not detector_singleton.is_ml_trained:
        try:
            await train_detector_from_db(db, mode="simulation")
        except ValueError:
            pass
