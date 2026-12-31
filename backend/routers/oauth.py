"""
Google OAuth2 Authentication Router

This module handles Google OAuth2 login flow:
1. GET /api/v1/auth/google - Redirects user to Google consent screen
2. GET /api/v1/auth/google/callback - Handles callback, creates/finds user, returns JWT
"""

import os
import secrets
from urllib.parse import urlencode

import httpx

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlmodel import Session

from backend.application.oauth.oauth_login import (
    OAuthAuthorizationCodeMissing,
    OAuthNotConfigured,
    OAuthProviderReturnedError,
    OAuthTokenExchangeFailed,
    OAuthUserInfoFetchFailed,
    OAuthUserInfoIncomplete,
    ProcessOAuthCallback,
    StartOAuthLogin,
)
from backend.crud.database import get_session
from backend.infrastructure.oauth.google_oauth_provider import (
    GoogleOAuthProvider,
    GoogleOAuthSettings,
)
from backend.infrastructure.oauth.sqlmodel_oauth_user_repository import (
    SqlModelOAuthUserRepository,
)
from backend.infrastructure.users.security_user_credentials import (
    JwtAccessTokenProvider,
)
from backend.utils.cookies import get_cookie_domain, get_cookie_settings
from backend.utils.log_manager import get_app_logger

router = APIRouter(prefix="/auth", tags=["oauth"])
logger = get_app_logger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


def get_google_oauth_settings() -> GoogleOAuthSettings:
    return GoogleOAuthSettings(
        client_id=os.getenv("GOOGLE_CLIENT_ID", ""),
        client_secret=os.getenv("GOOGLE_CLIENT_SECRET", ""),
        redirect_uri=os.getenv(
            "GOOGLE_REDIRECT_URI",
            "http://localhost:8000/api/v1/auth/google/callback",
        ),
        auth_url=GOOGLE_AUTH_URL,
        token_url=GOOGLE_TOKEN_URL,
        userinfo_url=GOOGLE_USERINFO_URL,
    )


def get_frontend_url() -> str:
    return os.getenv("FRONTEND_URL", "http://localhost:3228")


def get_start_google_login_use_case(
    settings: GoogleOAuthSettings = Depends(get_google_oauth_settings),
) -> StartOAuthLogin:
    return StartOAuthLogin(
        oauth_provider=GoogleOAuthProvider(settings),
    )


def get_process_google_callback_use_case(
    session: Session = Depends(get_session),
    settings: GoogleOAuthSettings = Depends(get_google_oauth_settings),
) -> ProcessOAuthCallback:
    return ProcessOAuthCallback(
        oauth_provider=GoogleOAuthProvider(settings),
        user_repository=SqlModelOAuthUserRepository(session),
        access_token_provider=JwtAccessTokenProvider(),
    )


STATE_COOKIE = "skyjet_google_state"
CALLBACK_PATH = "/api/v1/auth/google/callback"


def _frontend_error_redirect(error: str) -> RedirectResponse:
    response = RedirectResponse(url=f"{get_frontend_url()}/auth/login?{urlencode({'error': error})}")
    response.delete_cookie(STATE_COOKIE, path=CALLBACK_PATH)
    return response


@router.get("/google")
async def google_login(
    redirect: str | None = None,
    start_google_login_use_case: StartOAuthLogin = Depends(
        get_start_google_login_use_case
    ),
):
    """
    Redirect to Google OAuth2 consent screen.
    """
    try:
        authorization_url = start_google_login_use_case.execute(redirect=redirect)
    except OAuthNotConfigured:
        return _frontend_error_redirect("google_unconfigured")

    response = RedirectResponse(url=authorization_url.url)
    response.set_cookie(
        STATE_COOKIE, authorization_url.state, path=CALLBACK_PATH,
        max_age=600, httponly=True, secure=get_cookie_settings()["secure"], samesite="lax",
    )
    return response


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    error: str | None = None,
    state: str | None = None,
    process_google_callback_use_case: ProcessOAuthCallback = Depends(
        get_process_google_callback_use_case
    ),
):
    """
    Handle Google OAuth2 callback.
    """
    expected = request.cookies.get(STATE_COOKIE)
    if not state or not expected or not secrets.compare_digest(state.encode(), expected.encode()):
        return _frontend_error_redirect("google_state")
    try:
        result = await process_google_callback_use_case.execute(
            code=code,
            error=error,
            state=state,
        )
    except OAuthProviderReturnedError as exc:
        return _frontend_error_redirect("access_denied" if exc.error == "access_denied" else "google_failed")
    except httpx.RequestError:
        return _frontend_error_redirect("google_unavailable")
    except OAuthAuthorizationCodeMissing:
        logger.error("Google OAuth callback missing code")
        return _frontend_error_redirect("no_code")
    except OAuthTokenExchangeFailed as exc:
        logger.error(f"Failed to exchange code for token: {str(exc)}")
        return _frontend_error_redirect("token_exchange_failed")
    except OAuthUserInfoFetchFailed as exc:
        logger.error(f"Failed to fetch user info from Google: {str(exc)}")
        return _frontend_error_redirect("userinfo_failed")
    except OAuthUserInfoIncomplete:
        logger.error("Google user info missing email or id")
        return _frontend_error_redirect("missing_email")

    query = urlencode({"redirect": result.redirect_to})
    response = RedirectResponse(url=f"{get_frontend_url()}/auth/google/callback?{query}")
    response.delete_cookie(STATE_COOKIE, path=CALLBACK_PATH)

    cookie_settings = get_cookie_settings()
    response.set_cookie(
        key="access_token",
        value=result.access_token,
        httponly=cookie_settings["httponly"],
        secure=cookie_settings["secure"],
        samesite=cookie_settings["samesite"],
        max_age=cookie_settings["max_age"],
        domain=get_cookie_domain(),
    )

    return response
