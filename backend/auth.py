import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash

# Creates a password hasher using Argon2 
password_hash = PasswordHash.recommended()

# Secret string loaded from .env used to sign and verify JWTs.
# If it's missing from .env, Python raises a KeyError immediately on startup.
JWT_SECRET_KEY = os.environ["JWT_SECRET_KEY"]

# HS256 = HMAC with SHA-256 (symmetric signing: the same secret key signs and verifies).
ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_HOURS = 24


# FastAPI helper that looks for the "Authorization: Bearer <token>" header on requests
bearer_scheme = HTTPBearer()


def hash_password(password: str) -> str:
    """Turn a plain-text password into a secure Argon2 hash."""
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check whether a plain-text password matches the stored hash."""
    return password_hash.verify(plain_password, hashed_password)


def create_access_token(user_id: int, username: str) -> str:
    """Create a signed JWT (digital wristband) containing the user's id and expiration time."""
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)

    payload = {
        "sub": str(user_id),  
        "username": username,
        "exp": expire,        
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=ALGORITHM)


def get_current_user_id(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)) -> int:
    """
    FastAPI dependency that extracts and verifies the JWT from the Authorization header.
    If valid, it returns the user's integer ID. If not, it blocks the request with 401.
    """
    # HTTPBearer strips off the word "Bearer " and puts the raw token string in .credentials
    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
        return user_id
    except (jwt.InvalidTokenError, KeyError, ValueError):
        # Catch expired, tampered, or malformed tokens and return HTTP 401 Unauthorized.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )