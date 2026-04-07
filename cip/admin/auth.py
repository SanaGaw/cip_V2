from fastapi import HTTPException, Security
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from cip.config import settings
import logging

logger = logging.getLogger(__name__)
security = HTTPBasic()


async def verify_admin(credentials: HTTPBasicCredentials = Security(security)):
    if credentials.username != "admin" or credentials.password != settings.ADMIN_PASSWORD:
        logger.warning(f"Failed admin auth attempt: {credentials.username}")
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return credentials.username
