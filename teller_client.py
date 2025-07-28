import os
import httpx
import logging
from typing import List, Dict, Optional, Any
from datetime import datetime, timedelta
from dotenv import load_dotenv
import base64

from models import TellerAccount, TellerTransaction

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TellerClient:
    def __init__(self, access_token: str):
        self.access_token = access_token
        # Always use the same base URL - environment is determined by the token
        self.base_url = "https://api.teller.io"
        
        # Use Basic auth with access token as username
        auth_string = base64.b64encode(f"{access_token}:".encode()).decode()
        self.headers = {
            "Authorization": f"Basic {auth_string}",
            "Accept": "application/json"
        }
        
        # Certificate paths from environment
        self.cert_path = os.getenv("TELLER_CERT_PATH")
        self.key_path = os.getenv("TELLER_KEY_PATH")
        
        # Check if we're in sandbox mode
        self.is_sandbox = self.access_token.startswith("test_") or os.getenv("TELLER_ENVIRONMENT") == "sandbox"
        
        if not self.cert_path and not self.is_sandbox:
            logger.warning("No Teller certificates configured. API calls may fail in production.")
        
    async def get_accounts(self) -> List[TellerAccount]:
        # Configure client with certificates if available
        client_kwargs = {}
        if self.cert_path and self.key_path:
            client_kwargs['cert'] = (self.cert_path, self.key_path)
            
        async with httpx.AsyncClient(**client_kwargs) as client:
            logger.info(f"Fetching accounts from: {self.base_url}/accounts")
            logger.info(f"Headers: {self.headers}")
            response = await client.get(
                f"{self.base_url}/accounts",
                headers=self.headers
            )
            if response.status_code != 200:
                logger.error(f"Teller API Error: {response.status_code}")
                logger.error(f"Response: {response.text}")
            response.raise_for_status()
            accounts_data = response.json()
            
            # Log the response to debug the structure
            logger.info(f"Accounts response: {accounts_data}")
            
            accounts = []
            for acc in accounts_data:
                # Balance might need to be fetched separately
                account = TellerAccount(
                    id=acc["id"],
                    name=acc["name"],
                    type=acc["type"],
                    subtype=acc.get("subtype"),
                    status=acc.get("status", "open"),
                    balance=0.0,  # Will fetch separately if needed
                    currency=acc.get("currency", "USD"),
                    institution={
                        "id": acc["institution"]["id"],
                        "name": acc["institution"]["name"]
                    }
                )
                accounts.append(account)
                
            # Fetch balances for each account
            for account in accounts:
                try:
                    balance_info = await self.get_account_balance(account.id)
                    account.balance = balance_info["available"]
                except Exception as e:
                    logger.warning(f"Could not fetch balance for account {account.id}: {e}")
                    
            return accounts
    
    async def get_account_balance(self, account_id: str) -> Dict[str, float]:
        client_kwargs = {}
        if self.cert_path and self.key_path:
            client_kwargs['cert'] = (self.cert_path, self.key_path)
            
        async with httpx.AsyncClient(**client_kwargs) as client:
            response = await client.get(
                f"{self.base_url}/accounts/{account_id}/balances",
                headers=self.headers
            )
            response.raise_for_status()
            balance_data = response.json()
            
            return {
                "available": float(balance_data["available"]) / 100,
                "current": float(balance_data["ledger"]) / 100
            }
    
    async def get_transactions(
        self, 
        account_id: str, 
        days_back: int = 30,
        count: int = 100
    ) -> List[TellerTransaction]:
        from_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
        
        client_kwargs = {}
        if self.cert_path and self.key_path:
            client_kwargs['cert'] = (self.cert_path, self.key_path)
            
        async with httpx.AsyncClient(**client_kwargs) as client:
            response = await client.get(
                f"{self.base_url}/accounts/{account_id}/transactions",
                headers=self.headers,
                params={
                    "from_date": from_date,
                    "count": count
                }
            )
            response.raise_for_status()
            transactions_data = response.json()
            
            return [
                TellerTransaction(
                    id=tx["id"],
                    account_id=tx["account_id"],
                    amount=float(tx["amount"]) / 100,  # Convert cents to dollars
                    description=tx["description"],
                    date=tx["date"],
                    type=tx["type"],
                    category=tx.get("category", {}).get("primary"),
                    merchant_name=tx.get("merchant_name"),
                    pending=tx["status"] == "pending"
                )
                for tx in transactions_data
            ]
    
    async def get_all_accounts_with_transactions(
        self, 
        days_back: int = 30
    ) -> Dict[str, Any]:
        accounts = await self.get_accounts()
        result = {
            "accounts": [],
            "total_balance": 0.0,
            "transactions_summary": {
                "total_spent": 0.0,
                "total_income": 0.0,
                "transaction_count": 0
            }
        }
        
        for account in accounts:
            transactions = await self.get_transactions(account.id, days_back)
            
            account_data = {
                "account": account.dict(),
                "transactions": [tx.dict() for tx in transactions]
            }
            result["accounts"].append(account_data)
            result["total_balance"] += account.balance
            
            for tx in transactions:
                if not tx.pending:
                    result["transactions_summary"]["transaction_count"] += 1
                    if tx.amount < 0:
                        result["transactions_summary"]["total_spent"] += abs(tx.amount)
                    else:
                        result["transactions_summary"]["total_income"] += tx.amount
        
        return result


def get_teller_enrollment_url(user_id: str) -> str:
    application_id = os.getenv("TELLER_APPLICATION_ID")
    if not application_id:
        raise ValueError("TELLER_APPLICATION_ID not set in environment")
    
    # In production, you'd want to create a more secure user identifier
    user_identifier = base64.b64encode(f"user_{user_id}".encode()).decode()
    
    environment = os.getenv("TELLER_ENVIRONMENT", "sandbox")
    base_url = "https://teller.io/connect" if environment == "production" else "https://sandbox.teller.io/connect"
    
    return f"{base_url}/{application_id}?user_id={user_identifier}"