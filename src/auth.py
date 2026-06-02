import os
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Set

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import mysql.connector
from mysql.connector import Error
from pydantic import BaseModel, Field


bearer_scheme = HTTPBearer(auto_error=False, scheme_name="BearerAuth")
admin_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="AdminBearer")
logger = logging.getLogger("src.auth")


@dataclass
class AuthConfig:
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    admin_tokens: Set[str]


class TokenCreateRequest(BaseModel):
    token: Optional[str] = Field(default=None, min_length=3, max_length=255)
    active: bool = True


class TokenUpdateRequest(BaseModel):
    active: bool


class TokenResponse(BaseModel):
    id: int
    token: str
    active: bool
    created_at: datetime


class TokenListResponse(BaseModel):
    items: List[TokenResponse]
    limit: int
    offset: int


_config: Optional[AuthConfig] = None


def configure_auth(config: AuthConfig) -> None:
    global _config
    _config = config


def get_auth_config() -> AuthConfig:
    if _config is None:
        raise RuntimeError("Auth configuration has not been initialized")
    return _config


def build_auth_config_from_env() -> AuthConfig:
    return AuthConfig(
        db_host=os.getenv("DB_HOST", "figurinhas_mysql"),
        db_port=int(os.getenv("DB_PORT", "3306")),
        db_name=os.getenv("DB_NAME", ""),
        db_user=os.getenv("DB_USER", ""),
        db_password=os.getenv("DB_PASSWORD", ""),
        admin_tokens={
            token.strip()
            for token in os.getenv("ADMIN_API_TOKENS", "").split(",")
            if token.strip()
        },
    )


def get_admin_tokens() -> Set[str]:
    return get_auth_config().admin_tokens


class TokenRepository:
    def __init__(self) -> None:
        config = get_auth_config()
        if not all([config.db_name, config.db_user, config.db_password]):
            raise HTTPException(
                status_code=500,
                detail="Configuração do banco de dados incompleta",
            )
        self._config = config

    def _connect(self):
        return mysql.connector.connect(
            host=self._config.db_host,
            port=self._config.db_port,
            user=self._config.db_user,
            password=self._config.db_password,
            database=self._config.db_name,
        )

    def _row_to_token_response(self, row: dict) -> TokenResponse:
        return TokenResponse(**row)

    def list_tokens(
        self,
        active: Optional[bool],
        limit: int,
        offset: int,
    ) -> List[TokenResponse]:
        conn = None
        cursor = None
        try:
            conn = self._connect()
            cursor = conn.cursor(dictionary=True)
            query = "SELECT id, token, active, created_at FROM allowed_tokens"
            params: List[object] = []
            if active is not None:
                query += " WHERE active = %s"
                params.append(1 if active else 0)
            query += " ORDER BY id DESC LIMIT %s OFFSET %s"
            params.extend([limit, offset])
            cursor.execute(query, params)
            rows = cursor.fetchall() or []
            return [self._row_to_token_response(row) for row in rows]
        except Error:
            logger.exception("Erro ao listar tokens")
            raise HTTPException(status_code=500, detail="Erro ao listar tokens")
        finally:
            self._close(cursor, conn)

    def create_token(self, token: str, active: bool) -> TokenResponse:
        conn = None
        cursor = None
        try:
            conn = self._connect()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO allowed_tokens (token, active) VALUES (%s, %s)",
                (token, 1 if active else 0),
            )
            conn.commit()
            token_id = cursor.lastrowid
        except Error as exc:
            if getattr(exc, "errno", None) == 1062:
                raise HTTPException(status_code=409, detail="Token já existe")
            logger.exception("Erro ao criar token")
            raise HTTPException(status_code=500, detail="Erro ao criar token")
        finally:
            self._close(cursor, conn)
        return self.get_token(token_id)

    def set_active(self, token_id: int, active: bool) -> TokenResponse:
        conn = None
        cursor = None
        try:
            conn = self._connect()
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE allowed_tokens SET active = %s WHERE id = %s",
                (1 if active else 0, token_id),
            )
            conn.commit()
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Token não encontrado")
        except HTTPException:
            raise
        except Error:
            logger.exception("Erro ao atualizar token")
            raise HTTPException(status_code=500, detail="Erro ao atualizar token")
        finally:
            self._close(cursor, conn)
        return self.get_token(token_id)

    def delete_token(self, token_id: int) -> None:
        conn = None
        cursor = None
        try:
            conn = self._connect()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM allowed_tokens WHERE id = %s", (token_id,))
            conn.commit()
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Token não encontrado")
        except HTTPException:
            raise
        except Error:
            logger.exception("Erro ao remover token")
            raise HTTPException(status_code=500, detail="Erro ao remover token")
        finally:
            self._close(cursor, conn)

    def get_token(self, token_id: int) -> TokenResponse:
        conn = None
        cursor = None
        try:
            conn = self._connect()
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT id, token, active, created_at FROM allowed_tokens WHERE id = %s",
                (token_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Token não encontrado")
            return self._row_to_token_response(row)
        except HTTPException:
            raise
        except Error:
            logger.exception("Erro ao buscar token")
            raise HTTPException(status_code=500, detail="Erro ao buscar token")
        finally:
            self._close(cursor, conn)

    def get_token_by_value(self, token: str) -> Optional[TokenResponse]:
        conn = None
        cursor = None
        try:
            conn = self._connect()
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                "SELECT id, token, active, created_at FROM allowed_tokens WHERE token = %s AND active = 1",
                (token,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return self._row_to_token_response(row)
        except Error:
            logger.exception("Erro ao buscar token por valor")
            raise HTTPException(status_code=500, detail="Erro ao buscar token")
        finally:
            self._close(cursor, conn)

    def is_token_allowed(self, token: str) -> bool:
        return self.get_token_by_value(token) is not None

    def _close(self, cursor, conn) -> None:
        try:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
        except Exception:
            pass


def get_token_repo() -> TokenRepository:
    return TokenRepository()


def verify_bearer_token(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> TokenResponse:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Token ausente")

    if credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Token inválido")

    token = get_token_repo().get_token_by_value(credentials.credentials)
    if token is None:
        raise HTTPException(status_code=401, detail="Token não autorizado")

    return token


def verify_admin_token(
    credentials: HTTPAuthorizationCredentials = Depends(admin_bearer_scheme),
) -> None:
    admin_tokens = get_admin_tokens()
    if not admin_tokens:
        raise HTTPException(status_code=500, detail="Token admin não configurado")

    if credentials is None:
        raise HTTPException(status_code=401, detail="Token ausente")

    if credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Token inválido")

    if credentials.credentials not in admin_tokens:
        raise HTTPException(status_code=401, detail="Token não autorizado")
