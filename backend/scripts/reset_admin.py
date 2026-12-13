"""Forgot the password? Resets the 'admin' login to the default password (admin123).
The app asks for a new password right after signing in. Run via RESET_PASSWORD.bat."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.config import settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models import Base, User  # noqa: E402


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == settings.ADMIN_USERNAME))).scalar_one_or_none()
        if user is None:
            user = User(username=settings.ADMIN_USERNAME, full_name="Administrator", role="admin", password_hash="")
            db.add(user)
        user.password_hash = hash_password(settings.ADMIN_PASSWORD)
        user.role, user.is_active, user.must_change_password = "admin", True, True
        await db.commit()
    await engine.dispose()
    print(f"\n  Done. Sign in with:  {settings.ADMIN_USERNAME} / {settings.ADMIN_PASSWORD}")
    print("  You will be asked to choose a new password.\n")


asyncio.run(main())
