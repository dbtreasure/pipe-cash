import os
import json
import logging
from typing import Dict, Any, Optional
from claude_code_sdk import query, ClaudeCodeOptions, AssistantMessage, TextBlock
from teller_client import TellerClient
import asyncio

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class FinanceAgent:
    def __init__(self):
        self.system_prompt = """You are a helpful personal finance assistant analyzing banking data from the Teller API. 
        You help users understand their spending patterns, account balances, and financial trends.
        
        When analyzing finances:
        1. Be specific and accurate with numbers
        2. Provide actionable insights
        3. Identify patterns and trends
        4. Suggest ways to improve financial health
        5. Keep responses concise and voice-friendly (they may be read aloud later)
        
        The system will provide you with the relevant financial data based on the user's question.
        Always provide both the answer and your reasoning process."""
    
    async def process_query(
        self, 
        user_query: str,
        teller_access_token: str,
        include_transactions: bool = True,
        date_range_days: int = 30
    ) -> Dict[str, Any]:
        
        # Analyze the query to determine what data we need
        query_lower = user_query.lower()
        needs_transactions = any(word in query_lower for word in [
            'spend', 'spent', 'buy', 'bought', 'purchase', 'transaction', 
            'weekend', 'month', 'week', 'category', 'merchant', 'shop',
            'eating out', 'restaurant', 'coffee', 'starbucks', 'amazon'
        ])
        needs_balance_only = any(word in query_lower for word in [
            'balance', 'how much do i have', 'account total'
        ]) and not needs_transactions
        
        # Check for specific merchant searches
        merchant_keywords = ['starbucks', 'amazon', 'uber', 'target', 'walmart', 
                           'mcdonalds', "mcdonald's", 'whole foods', 'trader joe']
        specific_merchant = None
        for merchant in merchant_keywords:
            if merchant in query_lower:
                specific_merchant = merchant
                needs_transactions = True
                break
        
        # Get financial data from Teller based on query needs
        logger.info(f"Creating Teller client with token: {teller_access_token[:20]}..." if teller_access_token else "No token!")
        teller_client = TellerClient(teller_access_token)
        
        try:
            if needs_balance_only:
                # Just get account balances
                logger.info("Query only needs balances, fetching accounts only")
                accounts = await teller_client.get_accounts()
                financial_data = {
                    "accounts": [acc.__dict__ for acc in accounts],
                    "total_balance": sum(acc.balance for acc in accounts),
                    "transactions_summary": {
                        "total_spent": 0,
                        "total_income": 0,
                        "transaction_count": 0
                    }
                }
            else:
                # Get full data including transactions
                logger.info(f"Query needs transactions, fetching {date_range_days} days of data")
                financial_data = await teller_client.get_all_accounts_with_transactions(date_range_days)
                logger.info(f"Retrieved financial data: {len(financial_data.get('accounts', []))} accounts")
        except Exception as e:
            logger.error(f"Error fetching Teller data: {str(e)}")
            raise
        
        # Prepare the prompt for Claude
        data_description = "balance data only" if needs_balance_only else f"full transaction data for the last {date_range_days} days"
        
        prompt = f"""
User Question: {user_query}

Data Fetched: {data_description}
{f"Specific merchant filter: {specific_merchant}" if specific_merchant else ""}

Financial Data Available:
- Total Balance: ${financial_data['total_balance']:.2f}
- Number of Accounts: {len(financial_data['accounts'])}
"""
        
        if not needs_balance_only:
            prompt += f"""- Transactions Summary (last {date_range_days} days):
  - Total Spent: ${financial_data['transactions_summary']['total_spent']:.2f}
  - Total Income: ${financial_data['transactions_summary']['total_income']:.2f}
  - Transaction Count: {financial_data['transactions_summary']['transaction_count']}
"""

        prompt += f"""
Detailed Account Data:
{json.dumps(financial_data['accounts'], indent=2)}

Please analyze this data and answer the user's question. Provide:
1. A clear, concise answer
2. Your reasoning and calculations
3. Any relevant insights or suggestions
"""
        
        # Use Claude Code SDK to process the query
        # Combine system prompt with user prompt since query doesn't accept system_prompt
        full_prompt = f"{self.system_prompt}\n\n{prompt}"
        
        response_parts = []
        async for message in query(
            prompt=full_prompt,
            options=ClaudeCodeOptions(
                max_turns=1,  # Single turn for now
                # Enable tools if needed for calculations
            )
        ):
            # Handle AssistantMessage type - this contains the actual response
            if isinstance(message, AssistantMessage):
                # Extract text from content blocks
                if hasattr(message, 'content') and isinstance(message.content, list):
                    for block in message.content:
                        if isinstance(block, TextBlock):
                            response_parts.append(block.text)
                        elif isinstance(block, str):
                            response_parts.append(block)
                        elif hasattr(block, 'text'):
                            response_parts.append(block.text)
                        # Skip ToolUseBlock - we don't want to display tool usage to the user
                        elif block.__class__.__name__ == 'ToolUseBlock':
                            logger.debug(f"Skipping tool use: {block.name if hasattr(block, 'name') else 'unknown'}")
                            continue
            # Skip system and result messages
            elif message.__class__.__name__ in ['SystemMessage', 'ResultMessage']:
                logger.debug(f"Skipping {message.__class__.__name__}")
                continue
            # Handle string messages directly
            elif isinstance(message, str):
                response_parts.append(message)
            else:
                logger.debug(f"Unknown message type: {type(message)}")
        
        # Parse Claude's response
        full_response = "\n".join(response_parts)
        
        # Log the raw response for debugging
        logger.info(f"Raw Claude response parts count: {len(response_parts)}")
        if response_parts:
            logger.info(f"First response part preview: {str(response_parts[0])[:200]}...")
        
        # Extract just the answer from the response
        # The Claude SDK might be returning the answer directly
        answer = full_response
        
        # If we got no response parts, return an error message
        if not response_parts:
            answer = "I apologize, but I couldn't generate a response. Please try again."
        elif len(response_parts) == 1 and response_parts[0]:
            # If there's only one part, it's likely the direct answer
            answer = response_parts[0] if isinstance(response_parts[0], str) else str(response_parts[0])
        else:
            # Try to parse structured response
            if 'result="' in full_response:
                start = full_response.find('result="') + 8
                end = full_response.find('")', start)
                if end > start:
                    answer = full_response[start:end].replace('\\n', '\n')
            elif 'Based on' in full_response:
                # Try to extract the main content
                lines = full_response.split('\n')
                content_lines = []
                in_content = False
                for line in lines:
                    if 'Based on' in line:
                        in_content = True
                    if in_content and not line.startswith('SystemMessage') and not line.startswith('ResultMessage'):
                        content_lines.append(line)
                if content_lines:
                    answer = '\n'.join(content_lines).strip()
        
        logger.info(f"Extracted answer length: {len(answer)}")
        
        # Structure the response
        return {
            "answer": answer,
            "reasoning": "Analysis based on transaction data",
            "data_used": {
                "accounts_analyzed": len(financial_data['accounts']),
                "transactions_analyzed": financial_data['transactions_summary']['transaction_count'],
                "date_range_days": date_range_days
            },
            "suggestions": []  # Could extract these from Claude's response
        }


async def test_agent():
    # Example test function
    agent = FinanceAgent()
    
    # Mock data for testing
    test_query = "What's my spending pattern this month?"
    test_token = "test_token"  # Would be real in production
    
    try:
        result = await agent.process_query(
            user_query=test_query,
            teller_access_token=test_token,
            include_transactions=True,
            date_range_days=30
        )
        print("Agent Response:", json.dumps(result, indent=2))
    except Exception as e:
        print(f"Error: {e}")


if __name__ == "__main__":
    asyncio.run(test_agent())