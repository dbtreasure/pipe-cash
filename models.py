from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Column, Integer, String, DateTime, Text, Boolean
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


# SQLAlchemy Models
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    teller_access_token = Column(Text, nullable=True)  # Encrypted
    teller_enrollment_id = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# Pydantic Models
class UserCreate(BaseModel):
    email: EmailStr
    password: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    is_active: bool
    has_teller_connection: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


class FinanceQuery(BaseModel):
    query: str = Field(..., description="Natural language finance question")
    include_transactions: bool = Field(True, description="Whether to fetch transaction data")
    date_range_days: Optional[int] = Field(30, description="How many days of data to analyze")


class FinanceQueryResponse(BaseModel):
    answer: str = Field(..., description="The answer to the user's question")
    reasoning: Optional[str] = Field(None, description="Step-by-step reasoning")
    data_used: Optional[Dict[str, Any]] = Field(None, description="Summary of data analyzed")
    suggestions: Optional[List[str]] = Field(None, description="Follow-up suggestions")
    plot: Optional[str] = Field(None, description="Filename of generated plot if applicable")
    
    
class TellerAccount(BaseModel):
    id: str
    name: str
    type: str
    subtype: Optional[str]
    status: str
    balance: float
    currency: str
    institution: Dict[str, str]
    

class TellerTransaction(BaseModel):
    id: str
    account_id: str
    amount: float
    description: str
    date: str
    type: str
    category: Optional[str]
    merchant_name: Optional[str]
    pending: bool