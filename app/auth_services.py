import hashlib
import secrets
from datetime import UTC, date, datetime, timedelta

import jwt
from flask import current_app

from app.extensions import db_session
from app.models import RefreshToken, User


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    )
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_digest = stored_hash.split("$", maxsplit=1)
    except ValueError:
        return False

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    )
    return secrets.compare_digest(digest.hex(), expected_digest)


def create_user(
    firstname: str,
    lastname: str,
    email: str,
    password: str,
    date_of_birth: date,
) -> User:
    user = User(
        firstname=firstname,
        lastname=lastname,
        email=email,
        encrypted_password=hash_password(password),
        date_of_birth=date_of_birth,
    )
    db_session.add(user)
    db_session.commit()
    return user


def create_access_token(user: User) -> str:
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=current_app.config["JWT_ACCESS_EXPIRES_MINUTES"])
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "firstname": user.firstname,
        "lastname": user.lastname,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(
        payload,
        current_app.config["JWT_SECRET_KEY"],
        algorithm=current_app.config["JWT_ALGORITHM"],
    )


def _hash_raw_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_refresh_token(user: User) -> str:
    raw = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(
        days=current_app.config["JWT_REFRESH_EXPIRES_DAYS"]
    )
    db_session.add(
        RefreshToken(
            user_id=user.id,
            token=_hash_raw_token(raw),
            expires_at=expires_at,
        )
    )
    db_session.commit()
    return raw


def rotate_refresh_token(raw: str) -> tuple[User, str, str]:
    record = RefreshToken.query.filter_by(token=_hash_raw_token(raw)).first()
    if record is None:
        raise ValueError("Invalid refresh token")

    if record.expires_at.replace(tzinfo=UTC) < datetime.now(UTC):
        db_session.delete(record)
        db_session.commit()
        raise ValueError("Refresh token expired")

    user = User.query.get(record.user_id)
    db_session.delete(record)
    db_session.commit()

    new_access = create_access_token(user)
    new_refresh = create_refresh_token(user)
    return user, new_access, new_refresh


def revoke_refresh_token(raw: str) -> None:
    RefreshToken.query.filter_by(token=_hash_raw_token(raw)).delete()
    db_session.commit()
