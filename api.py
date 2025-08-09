import os
import logging
from datetime import timedelta, datetime
from typing import Dict, Any
import uuid
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from dotenv import load_dotenv
from pathlib import Path
import asyncio
import json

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

# In-memory session storage for pre-fetched financial data
# In production, use Redis or similar
financial_data_cache: Dict[str, Dict[str, Any]] = {}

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

# Mount static files for serving plots
static_dir = Path("static")
static_dir.mkdir(exist_ok=True)
plots_dir = static_dir / "plots"
plots_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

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


@app.post("/query-stream")
async def query_finances_stream(
    query: FinanceQuery,
    current_user: User = Depends(get_current_user)
):
    """Stream finance query responses using Server-Sent Events"""
    logger.info(f"Streaming query from user: {current_user.email}")
    
    if not current_user.teller_access_token:
        raise HTTPException(
            status_code=400,
            detail="Please connect your bank account first"
        )
    
    async def generate():
        try:
            # Import here to avoid circular imports
            from claude_code_sdk import query as claude_query, ClaudeCodeOptions, AssistantMessage, TextBlock
            
            # Send initial status
            yield f"data: {json.dumps({'type': 'status', 'message': 'Fetching financial data...'})}\n\n"
            
            # Get financial data from Teller
            from teller_client import TellerClient
            teller_client = TellerClient(current_user.teller_access_token)
            
            # Analyze the query to determine what data we need
            query_lower = query.query.lower()
            needs_transactions = any(word in query_lower for word in [
                'spend', 'spent', 'buy', 'bought', 'purchase', 'transaction', 
                'weekend', 'month', 'week', 'category', 'merchant', 'shop'
            ])
            
            if needs_transactions:
                financial_data = await teller_client.get_all_accounts_with_transactions(
                    query.date_range_days or 30
                )
            else:
                accounts = await teller_client.get_accounts()
                financial_data = {
                    "accounts": [acc.__dict__ for acc in accounts],
                    "total_balance": sum(acc.balance for acc in accounts),
                    "transactions_summary": {"total_spent": 0, "total_income": 0, "transaction_count": 0}
                }
            
            yield f"data: {json.dumps({'type': 'status', 'message': 'Analyzing with AI...'})}\n\n"
            
            # Build the prompt (similar to FinanceAgent)
            agent = FinanceAgent()
            prompt = f"""
User Question: {query.query}

Financial Data Available:
- Total Balance: ${financial_data['total_balance']:.2f}
- Number of Accounts: {len(financial_data['accounts'])}
- Transactions Summary: {financial_data['transactions_summary']['transaction_count']} transactions

Detailed Account Data:
{json.dumps(financial_data['accounts'], indent=2)}

Please analyze this data and answer the user's question. Provide:
1. A clear, concise answer
2. Your reasoning and calculations
3. Any relevant insights or suggestions

If you determine that a visualization would help illustrate patterns, trends, or comparisons in the data,
create a Python script using matplotlib. When creating visualizations:

IMPORTANT: Write your Python script to /tmp/ directory to avoid server restarts.
For example: /tmp/finance_analysis_script.py

The script should:
- Save the plot to: static/plots/finance_plot_[random_id].png
- Use matplotlib, pandas, and datetime as needed
- Set figure size to (10, 6) for web display
- Use professional styling with clear labels
- Save with dpi=150 and bbox_inches='tight'
- Close the figure with plt.close() to free memory

You have Write and Bash tools available. Write scripts to /tmp/ and execute from there.
"""
            
            full_prompt = f"{agent.system_prompt}\n\n{prompt}"
            
            # Stream Claude's response
            response_text = ""
            async for message in claude_query(
                prompt=full_prompt,
                options=ClaudeCodeOptions(
                    max_turns=5,
                    allowed_tools=["Write", "Bash"],
                )
            ):
                logger.info(f"Received message type: {type(message).__name__}")
                
                # Handle ResultMessage (tool outputs)
                if type(message).__name__ == 'ResultMessage':
                    logger.info("Received tool result message")
                    # Tool results might contain important info
                    continue
                
                if isinstance(message, AssistantMessage):
                    # Handle content as string
                    if hasattr(message, 'content') and isinstance(message.content, str):
                        if message.content:
                            response_text += message.content
                            yield f"data: {json.dumps({'type': 'content', 'text': message.content})}\n\n"
                            await asyncio.sleep(0)
                    # Handle content as list
                    elif hasattr(message, 'content') and isinstance(message.content, list):
                        logger.info(f"Message has {len(message.content)} content blocks")
                        for block in message.content:
                            block_type = type(block).__name__
                            logger.info(f"Processing block type: {block_type}")
                            
                            if isinstance(block, TextBlock) or hasattr(block, 'text'):
                                chunk = block.text if hasattr(block, 'text') else str(block)
                                if chunk:
                                    response_text += chunk
                                    yield f"data: {json.dumps({'type': 'content', 'text': chunk})}\n\n"
                                    await asyncio.sleep(0)  # Force flush
                            elif block.__class__.__name__ == 'ToolUseBlock':
                                tool_name = getattr(block, 'name', 'unknown')
                                logger.info(f"Tool use: {tool_name}")
                                yield f"data: {json.dumps({'type': 'tool_use', 'tool': tool_name})}\n\n"
                                await asyncio.sleep(0)  # Force flush
                            else:
                                # Debug: log other block types
                                logger.warning(f"Unknown block type in stream: {block_type}, attrs: {dir(block)}")
                    else:
                        logger.warning(f"AssistantMessage has unexpected content type: {type(getattr(message, 'content', None))}")
            
            # Wait a bit for any async file operations to complete
            await asyncio.sleep(1)
            
            # Check for generated plots
            from pathlib import Path
            import time
            plots_dir = Path("static/plots")
            plot_files = list(plots_dir.glob("finance_plot_*.png"))
            plot_files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
            
            current_time = time.time()
            for plot_file in plot_files:
                if current_time - plot_file.stat().st_mtime < 30:  # Increased window to 30 seconds
                    logger.info(f"Found plot file: {plot_file.name}")
                    yield f"data: {json.dumps({'type': 'plot', 'filename': plot_file.name})}\n\n"
                    break
            else:
                logger.info("No recent plot files found")
            
            # Log final response length
            logger.info(f"Total response length: {len(response_text)} characters")
            
            # Send completion
            yield f"data: {json.dumps({'type': 'complete'})}\n\n"
            
        except Exception as e:
            logger.error(f"Error in stream: {str(e)}", exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
    
    return StreamingResponse(generate(), media_type="text/event-stream")


@app.post("/prefetch-financial-data")
async def prefetch_financial_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Pre-fetch all financial data for the user and store in session"""
    logger.info(f"Pre-fetching financial data for user: {current_user.email}")
    
    if not current_user.teller_access_token:
        raise HTTPException(
            status_code=400,
            detail="Bank connection required. Please connect your bank account first."
        )
    
    try:
        # Create a session ID
        session_id = str(uuid.uuid4())
        
        # Fetch all financial data
        from teller_client import TellerClient
        teller_client = TellerClient(current_user.teller_access_token)
        financial_data = await teller_client.get_all_accounts_with_transactions(90)  # Get 90 days of data
        
        # Store in cache with timestamp
        financial_data_cache[session_id] = {
            "user_id": current_user.id,
            "data": financial_data,
            "timestamp": datetime.utcnow(),
            "expires_at": datetime.utcnow() + timedelta(hours=1)  # 1 hour expiry
        }
        
        logger.info(f"Cached financial data for session: {session_id}")
        
        return {
            "session_id": session_id,
            "accounts": len(financial_data.get("accounts", [])),
            "transactions": financial_data.get("transactions_summary", {}).get("transaction_count", 0),
            "expires_in_seconds": 3600
        }
        
    except Exception as e:
        logger.error(f"Error pre-fetching data: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Error fetching financial data: {str(e)}"
        )


@app.post("/query-cached", response_model=FinanceQueryResponse)
async def query_finances_cached(
    query: FinanceQuery,
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Query finances using pre-fetched cached data"""
    logger.info(f"Cached query from user: {current_user.email}, session: {session_id}")
    
    # Check if session exists and is valid
    if session_id not in financial_data_cache:
        raise HTTPException(
            status_code=404,
            detail="Session not found. Please pre-fetch data first."
        )
    
    session_data = financial_data_cache[session_id]
    
    # Verify session belongs to user
    if session_data["user_id"] != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Session does not belong to current user"
        )
    
    # Check if session expired
    if datetime.utcnow() > session_data["expires_at"]:
        del financial_data_cache[session_id]
        raise HTTPException(
            status_code=410,
            detail="Session expired. Please pre-fetch data again."
        )
    
    try:
        logger.info(f"Processing cached query: {query.query}")
        
        # Create agent and process with cached data
        agent = FinanceAgent()
        
        # Create a modified process method that uses cached data
        financial_data = session_data["data"]
        
        # Format the prompt for Claude with cached data
        prompt = f"""
User Question: {query.query}

Using CACHED financial data (pre-fetched at session start):

Financial Data Available:
- Total Balance: ${financial_data['total_balance']:.2f}
- Number of Accounts: {len(financial_data['accounts'])}
- Transactions Summary (last 90 days):
  - Total Spent: ${financial_data['transactions_summary']['total_spent']:.2f}
  - Total Income: ${financial_data['transactions_summary']['total_income']:.2f}
  - Transaction Count: {financial_data['transactions_summary']['transaction_count']}

Detailed Account Data:
{agent._format_accounts_for_prompt(financial_data['accounts'])}

Please analyze this data and answer the user's question. Provide:
1. A clear, concise answer
2. Your reasoning and calculations
3. Any relevant insights or suggestions
"""
        
        # Process with Claude (we'll need to make this method accessible)
        from claude_code_sdk import query as claude_query, ClaudeCodeOptions, AssistantMessage, TextBlock
        
        full_prompt = f"{agent.system_prompt}\n\n{prompt}"
        
        response_parts = []
        async for message in claude_query(
            prompt=full_prompt,
            options=ClaudeCodeOptions(
                max_turns=1,
            )
        ):
            if isinstance(message, AssistantMessage):
                if hasattr(message, 'content') and isinstance(message.content, list):
                    for block in message.content:
                        if isinstance(block, TextBlock):
                            response_parts.append(block.text)
                        elif isinstance(block, str):
                            response_parts.append(block)
                        elif hasattr(block, 'text'):
                            response_parts.append(block.text)
                        elif block.__class__.__name__ == 'ToolUseBlock':
                            logger.debug(f"Skipping tool use: {block.name if hasattr(block, 'name') else 'unknown'}")
                            continue
            elif message.__class__.__name__ in ['SystemMessage', 'ResultMessage']:
                logger.debug(f"Skipping {message.__class__.__name__}")
                continue
            elif isinstance(message, str):
                response_parts.append(message)
        
        full_response = "\n".join(response_parts)
        
        return FinanceQueryResponse(
            answer=full_response if response_parts else "I couldn't generate a response. Please try again.",
            reasoning="Analysis based on cached transaction data",
            data_used={
                "accounts_analyzed": len(financial_data['accounts']),
                "transactions_analyzed": financial_data['transactions_summary']['transaction_count'],
                "date_range_days": 90,
                "cached": True,
                "session_id": session_id
            }
        )
        
    except Exception as e:
        logger.error(f"Error processing cached query: {str(e)}", exc_info=True)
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