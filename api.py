import os
import logging
from datetime import timedelta
from typing import Dict, Any
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from database import get_db, init_db
from models import UserCreate, UserLogin, UserResponse, FinanceQuery, FinanceQueryResponse, User
from auth import (
    authenticate_user, 
    create_user, 
    create_access_token, 
    get_current_user,
    get_user_by_email,
    ACCESS_TOKEN_EXPIRE_MINUTES
)
from claude_agent import FinanceAgent
from teller_client import get_teller_enrollment_url

load_dotenv()

app = FastAPI(title="Pipe Cash API", version="0.1.0")

# CORS middleware for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8101",  # Local development
        "https://*.ngrok.io",     # ngrok tunnels
        "https://*.ngrok-free.app"  # new ngrok domains
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    init_db()


@app.get("/")
async def root():
    return {"message": "Pipe Cash API", "status": "healthy"}


@app.post("/register", response_model=UserResponse)
async def register(user: UserCreate, db: Session = Depends(get_db)):
    db_user = get_user_by_email(db, email=user.email)
    if db_user:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )
    
    new_user = create_user(db, user)
    return UserResponse(
        id=new_user.id,
        email=new_user.email,
        is_active=new_user.is_active,
        has_teller_connection=bool(new_user.teller_access_token),
        created_at=new_user.created_at
    )


@app.post("/token")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.email}, 
        expires_delta=access_token_expires
    )
    
    return {"access_token": access_token, "token_type": "bearer"}


@app.get("/me", response_model=UserResponse)
async def read_users_me(current_user: User = Depends(get_current_user)):
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        is_active=current_user.is_active,
        has_teller_connection=bool(current_user.teller_access_token),
        created_at=current_user.created_at
    )


@app.get("/teller/enrollment-url")
async def get_teller_enrollment(current_user: User = Depends(get_current_user)):
    try:
        enrollment_url = get_teller_enrollment_url(str(current_user.id))
        return {"enrollment_url": enrollment_url}
    except ValueError as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


@app.post("/teller/callback")
async def teller_callback(
    enrollment_data: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Handle Teller enrollment callback
    # Extract data from the enrollment
    access_token = enrollment_data.get("access_token")
    enrollment_id = enrollment_data.get("enrollment_id")
    institution_name = enrollment_data.get("institution_name")
    
    if not access_token:
        raise HTTPException(
            status_code=400,
            detail="No access token provided"
        )
    
    # TODO: In production, encrypt the access token before storing
    # For now, we'll store it as-is (NOT SECURE FOR PRODUCTION)
    current_user.teller_access_token = access_token
    current_user.teller_enrollment_id = enrollment_id
    
    # You might want to store institution name in a separate field
    # For now, we'll just log it
    logger.info(f"User {current_user.email} connected to {institution_name}")
    
    db.commit()
    
    return {"message": "Teller account connected successfully", "institution": institution_name}


@app.post("/query", response_model=FinanceQueryResponse)
async def query_finances(
    query: FinanceQuery,
    current_user: User = Depends(get_current_user)
):
    logger.info(f"Query from user: {current_user.email}")
    logger.info(f"User has Teller token: {bool(current_user.teller_access_token)}")
    
    if not current_user.teller_access_token:
        raise HTTPException(
            status_code=400,
            detail="Please connect your bank account first"
        )
    
    try:
        logger.info(f"Processing query: {query.query}")
        agent = FinanceAgent()
        result = await agent.process_query(
            user_query=query.query,
            teller_access_token=current_user.teller_access_token,
            include_transactions=query.include_transactions,
            date_range_days=query.date_range_days or 30
        )
        
        return FinanceQueryResponse(**result)
    
    except Exception as e:
        logger.error(f"Error processing query: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Error processing query: {str(e)}"
        )


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "services": {
            "database": "connected",
            "claude": "ready",
            "teller": "configured"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app, 
        host=os.getenv("API_HOST", "0.0.0.0"), 
        port=int(os.getenv("API_PORT", 8000))
    )