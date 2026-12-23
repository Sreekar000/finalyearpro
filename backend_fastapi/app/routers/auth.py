from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User, Watchlist
from app.providers.manager import market_data_manager
from app.schemas import AuthResponse, LoginRequest, SignupRequest, UserResponse, UserSettingsUpdate
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.services.scheduler import is_nse_market_open

router = APIRouter(prefix="/api/auth", tags=["Authentication & Profile"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    user = User(
        name=payload.name.strip(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role="user",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Create a default empty watchlist for convenience
    wl = Watchlist(user_id=user.id, name="Core Watchlist")
    db.add(wl)
    db.commit()

    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")

    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)


@router.put("/me", response_model=UserResponse)
def update_me(
    payload: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = payload.model_dump(exclude_unset=True)
    for key, val in data.items():
        setattr(current_user, key, val)
    db.commit()
    db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.get("/system-status")
def system_status():
    market_open, market_msg = is_nse_market_open()
    return {
        "app_title": settings.APP_TITLE,
        "version": settings.APP_VERSION,
        "database_dialect": "sqlite" if settings.is_sqlite else "postgresql",
        "market_open": market_open,
        "market_status": market_msg,
        "providers": market_data_manager.get_provider_status(),
        "llm_provider": settings.LLM_PROVIDER,
        "llm_configured": bool(
            (settings.LLM_PROVIDER == "openai" and settings.OPENAI_API_KEY)
            or (settings.LLM_PROVIDER == "gemini" and settings.GEMINI_API_KEY)
            or (settings.LLM_PROVIDER == "anthropic" and settings.ANTHROPIC_API_KEY)
        ),
        "scheduler_enabled": settings.SCHEDULER_ENABLED,
        "scan_interval_minutes": settings.SCAN_INTERVAL_MINUTES,
    }
