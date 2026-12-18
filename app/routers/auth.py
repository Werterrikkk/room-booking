from typing import Annotated

from fastapi import APIRouter, Depends

from app.dependencies import auth_service
from app.schemas import TokenRequest, TokenResponse
from app.services.auth import AuthService

router = APIRouter()


@router.post("/auth/token", operation_id="issueToken")
async def issue_token(
    data: TokenRequest, auth: Annotated[AuthService, Depends(auth_service)]
) -> TokenResponse:
    return await auth.login(data)
