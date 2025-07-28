"""
Custom tool for Claude Code SDK to interact with Teller API
"""
import json
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from teller_client import TellerClient

logger = logging.getLogger(__name__)


class TellerTool:
    """Tool that allows Claude to query Teller API on demand"""
    
    def __init__(self, access_token: str):
        self.client = TellerClient(access_token)
        
    async def get_accounts(self) -> str:
        """Get all user accounts"""
        try:
            accounts = await self.client.get_accounts()
            return json.dumps([{
                "id": acc.id,
                "name": acc.name,
                "type": acc.type,
                "balance": acc.balance,
                "institution": acc.institution["name"]
            } for acc in accounts], indent=2)
        except Exception as e:
            return f"Error fetching accounts: {str(e)}"
    
    async def get_account_balance(self, account_id: str) -> str:
        """Get balance for a specific account"""
        try:
            balance = await self.client.get_account_balance(account_id)
            return json.dumps(balance, indent=2)
        except Exception as e:
            return f"Error fetching balance: {str(e)}"
    
    async def get_transactions(
        self, 
        account_id: str, 
        days_back: int = 30,
        count: int = 100
    ) -> str:
        """Get transactions for a specific account"""
        try:
            transactions = await self.client.get_transactions(
                account_id, days_back, count
            )
            return json.dumps([{
                "date": tx.date,
                "amount": tx.amount,
                "description": tx.description,
                "merchant": tx.merchant_name,
                "category": tx.category
            } for tx in transactions], indent=2)
        except Exception as e:
            return f"Error fetching transactions: {str(e)}"
    
    async def search_transactions(
        self,
        query: str,
        days_back: int = 30
    ) -> str:
        """Search transactions across all accounts"""
        try:
            # Get all accounts with transactions
            data = await self.client.get_all_accounts_with_transactions(days_back)
            
            # Search through transactions
            matching = []
            query_lower = query.lower()
            
            for account in data["accounts"]:
                for tx in account.get("transactions", []):
                    # Search in description and merchant name
                    if (query_lower in tx.description.lower() or 
                        (tx.merchant_name and query_lower in tx.merchant_name.lower())):
                        matching.append({
                            "account": account["name"],
                            "date": tx.date,
                            "amount": tx.amount,
                            "description": tx.description,
                            "merchant": tx.merchant_name,
                            "category": tx.category
                        })
            
            # Sort by date
            matching.sort(key=lambda x: x["date"], reverse=True)
            
            return json.dumps({
                "query": query,
                "matches": len(matching),
                "transactions": matching
            }, indent=2)
            
        except Exception as e:
            return f"Error searching transactions: {str(e)}"
    
    async def get_spending_by_category(
        self,
        days_back: int = 30
    ) -> str:
        """Get spending breakdown by category"""
        try:
            data = await self.client.get_all_accounts_with_transactions(days_back)
            
            # Aggregate by category
            categories = {}
            for account in data["accounts"]:
                for tx in account.get("transactions", []):
                    if tx.amount < 0:  # Only expenses
                        category = tx.category or "uncategorized"
                        if category not in categories:
                            categories[category] = {
                                "total": 0,
                                "count": 0,
                                "transactions": []
                            }
                        categories[category]["total"] += abs(tx.amount)
                        categories[category]["count"] += 1
            
            # Sort by total spent
            sorted_categories = sorted(
                categories.items(), 
                key=lambda x: x[1]["total"], 
                reverse=True
            )
            
            return json.dumps({
                "period_days": days_back,
                "categories": [
                    {
                        "name": cat,
                        "total_spent": round(data["total"], 2),
                        "transaction_count": data["count"]
                    }
                    for cat, data in sorted_categories
                ]
            }, indent=2)
            
        except Exception as e:
            return f"Error analyzing spending: {str(e)}"


def create_teller_tool_functions(access_token: str) -> Dict[str, Any]:
    """Create tool functions that can be passed to Claude Code SDK"""
    tool = TellerTool(access_token)
    
    return {
        "teller_get_accounts": tool.get_accounts,
        "teller_get_balance": tool.get_account_balance,
        "teller_get_transactions": tool.get_transactions,
        "teller_search_transactions": tool.search_transactions,
        "teller_spending_by_category": tool.get_spending_by_category
    }