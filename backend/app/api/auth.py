import base64
import binascii

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_token, current_user, password_hash, verify_password
from app.models import MemberAccount, User

router = APIRouter(prefix="/auth", tags=["身份认证"])


class RegisterBody(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)


class LoginBody(BaseModel):
    email: EmailStr
    password: str


class ProfileBody(BaseModel):
    display_name: str = Field(min_length=1, max_length=80)
    avatar_data_url: str | None = Field(default=None, max_length=180000)


def validate_avatar(value: str | None) -> None:
    """只接受有限大小的 JPEG 数据 URL，不接受 SVG、HTML 或外部 URL。"""
    if value is None:
        return
    prefix = "data:image/jpeg;base64,"
    if not value.startswith(prefix) or len(value) > 180000:
        raise HTTPException(422, "头像必须为有效的 JPEG 图片，编码长度不超过 180000 字符")
    try:
        data = base64.b64decode(value[len(prefix):], validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "头像编码无效") from None
    if len(data) < 16 or not data.startswith(b"\xff\xd8\xff") or not data.endswith(b"\xff\xd9"):
        raise HTTPException(422, "头像不是有效的 JPEG 图片数据")


def user_data(user: User) -> dict:
    return {"id": user.id, "email": user.email, "display_name": user.display_name, "role": user.role,
            "avatar_data_url": user.avatar_data_url}


@router.post("/register", status_code=201)
def register(body: RegisterBody, request: Request, db: Session = Depends(get_db)):
    email = str(body.email).lower()
    user = User(email=email, password_hash=password_hash(body.password),
                display_name=body.display_name.strip(), role="CONSUMER", status="ACTIVE")
    db.add(user)
    try:
        db.flush()
        db.add(MemberAccount(user_id=user.id, points_balance=0))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "该邮箱已注册") from None
    return {"data": user_data(user), "error": None, "request_id": request.state.request_id}


@router.post("/login")
def login(body: LoginBody, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    if user is None or user.status != "ACTIVE" or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "邮箱或密码错误")
    return {"data": {"access_token": create_token(user.id), "token_type": "bearer", "user": user_data(user)},
            "error": None, "request_id": request.state.request_id}


@router.get("/me")
def me(request: Request, user: User = Depends(current_user)):
    return {"data": user_data(user), "error": None, "request_id": request.state.request_id}


@router.patch("/me")
def update_me(body: ProfileBody, request: Request, user: User = Depends(current_user),
              db: Session = Depends(get_db)):
    """仅更新登录账号自身的昵称与头像，不修改邮箱、角色或员工档案。"""
    display_name = body.display_name.strip()
    if not display_name:
        raise HTTPException(422, "昵称不能为空")
    if "avatar_data_url" in body.model_fields_set:
        validate_avatar(body.avatar_data_url)
        user.avatar_data_url = body.avatar_data_url
    user.display_name = display_name
    db.commit()
    db.refresh(user)
    return {"data": user_data(user), "error": None, "request_id": request.state.request_id}
