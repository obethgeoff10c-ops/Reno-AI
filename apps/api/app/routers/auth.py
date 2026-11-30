import hashlib
import secrets
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import Agency, LoginAttempt, PasswordResetToken, User, UserSession, Workspace, now_utc
from ..ratelimit import login_rate_limit
from ..schemas import LoginRequest, RegisterRequest, UserOut
from ..security import create_access_token, decode_access_claims, decrypt_secret, hash_password, verify_password
from ..services.security_center import parse_device_label, verify_totp_code
from ..slugs import unique_slug


router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "")


def _set_session_cookie(response: Response, user: User, jti: str | None = None) -> None:
    settings = get_settings()
    response.set_cookie(
        key="access_token",
        value=create_access_token(str(user.id), jti=jti),
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.access_token_minutes * 60,
        path="/",
    )


def _create_user_session(db: Session, user: User, request: Request) -> str:
    settings = get_settings()
    jti = secrets.token_hex(24)
    ua = request.headers.get("user-agent", "")[:400]
    sess = UserSession(
        user_id=user.id,
        agency_id=user.agency_id,
        token_jti=jti,
        ip_address=_client_ip(request),
        user_agent=ua,
        device_label=parse_device_label(ua),
        expires_at=now_utc() + timedelta(minutes=settings.access_token_minutes),
    )
    db.add(sess)
    return jti


def _registration_open(db: Session) -> bool:
    return db.scalar(select(Agency.id).limit(1)) is None


@router.get("/status", dependencies=[Depends(login_rate_limit)])
def auth_status(db: Session = Depends(get_db)):
    has_agency = db.scalar(select(Agency.id).limit(1)) is not None
    return {
        "needs_setup": not has_agency,
        "registration_open": not has_agency,
    }


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(login_rate_limit)],
)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    db.execute(text("LOCK TABLE agencies IN EXCLUSIVE MODE"))
    if not _registration_open(db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Registration is closed on this instance",
        )
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="A user with that email already exists")
    agency_name = payload.agency_name.strip()
    agency = Agency(name=agency_name, slug=unique_slug(db, Agency, "slug", agency_name))
    user = User(
        agency=agency,
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        is_super_admin=True,
        email_verification_token=secrets.token_urlsafe(32),
        last_login_at=now_utc(),
    )
    db.add(user)
    db.flush()
    db.add(Workspace(agency_id=agency.id, name="Default Workspace", slug="default", is_default=True))
    jti = _create_user_session(db, user, request)
    db.commit()
    db.refresh(user)
    _set_session_cookie(response, user, jti=jti)
    return user


@router.post("/login", response_model=UserOut, dependencies=[Depends(login_rate_limit)])
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.lower()
    ip = _client_ip(request)
    ua = request.headers.get("user-agent", "")[:400]
    user = db.scalar(select(User).where(User.email == email))

    if not user or not verify_password(payload.password, user.password_hash):
        db.add(LoginAttempt(
            email=email,
            user_id=user.id if user else None,
            agency_id=user.agency_id if user else None,
            ip_address=ip,
            user_agent=ua,
            success=False,
            failure_reason="invalid_credentials",
        ))
        db.commit()
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated")

    if user.mfa_enabled and user.mfa_secret_encrypted:
        if not payload.mfa_code:
            raise HTTPException(status_code=403, detail="MFA_REQUIRED")
        secret = decrypt_secret(user.mfa_secret_encrypted)
        if not verify_totp_code(secret, payload.mfa_code):
            db.add(LoginAttempt(
                email=email, user_id=user.id, agency_id=user.agency_id,
                ip_address=ip, user_agent=ua, success=False, failure_reason="invalid_mfa",
            ))
            db.commit()
            raise HTTPException(status_code=401, detail="Invalid 6-digit MFA code")

    user.last_login_at = now_utc()
    db.add(LoginAttempt(
        email=email, user_id=user.id, agency_id=user.agency_id,
        ip_address=ip, user_agent=ua, success=True,
    ))
    jti = _create_user_session(db, user, request)
    db.commit()
    db.refresh(user)
    _set_session_cookie(response, user, jti=jti)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    access_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    if access_token:
        claims = decode_access_claims(access_token)
        jti = claims.get("jti") if claims else None
        if jti:
            sess = db.scalar(select(UserSession).where(UserSession.token_jti == jti))
            if sess and sess.revoked_at is None:
                sess.revoked_at = now_utc()
                db.commit()
    response.delete_cookie("access_token", path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


@router.post("/forgot-password", dependencies=[Depends(login_rate_limit)])
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=now_utc() + timedelta(hours=1),
        ))
        db.commit()
    return {"message": "If an account exists for that email, a password reset link has been issued."}


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/reset-password", dependencies=[Depends(login_rate_limit)])
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    token_hash = hashlib.sha256(payload.token.encode()).hexdigest()
    rec = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash))
    if not rec or rec.used_at is not None or rec.expires_at < now_utc():
        raise HTTPException(status_code=400, detail="Reset token is invalid or expired")
    user = db.get(User, rec.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.password_hash = hash_password(payload.new_password)
    rec.used_at = now_utc()
    db.commit()
    return {"reset": True}
