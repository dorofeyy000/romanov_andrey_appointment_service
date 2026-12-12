from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User

SESSION_COOKIE="session_user_id"

def session_user_id(request: Request) -> int:
    user_id=request.cookies.get(SESSION_COOKIE)
    if not user_id or not user_id.isdigit():
        raise HTTPException(status_code=401,detail="Требуется авторизация")
    return int(user_id)

def require_active_user(user: User | None) -> User:
    if not user or not user.is_active:
        raise HTTPException(status_code=401,detail="Требуется авторизация")
    return user

def get_current_user(request: Request, db: Session = Depends(get_db)):
    return require_active_user(db.get(User, session_user_id(request)))
