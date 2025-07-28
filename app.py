import os
import logging
from fasthtml.common import *
import httpx
from dotenv import load_dotenv
import json
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from teller_connect import TellerConnect, create_teller_script_tag

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

API_BASE_URL = "http://localhost:8100"

app, rt = fast_app(
    hdrs=(
        Link(rel="stylesheet", href="https://cdn.jsdelivr.net/npm/@picocss/pico@2/css/pico.min.css"),
        Script(src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"),
        Style("""
            #markdown-content h2 { 
                font-size: 1.2em; 
                margin-top: 1em; 
                margin-bottom: 0.5em;
                color: var(--primary);
            }
            #markdown-content ul { 
                margin: 0.5em 0; 
            }
            #markdown-content li {
                margin: 0.3em 0;
            }
            #markdown-content strong {
                color: var(--primary);
            }
        """)
    )
)



@rt("/")
async def get(request: Request):
    # Check for JWT token in cookie
    token = request.cookies.get("access_token")
    
    if token:
        # Validate token by calling /me endpoint
        headers = {"Authorization": f"Bearer {token}"}
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{API_BASE_URL}/me",
                    headers=headers
                )
                if response.status_code == 200:
                    user_data = response.json()
                    user_email = user_data.get("email")
                    has_teller = user_data.get("has_teller_connection", False)
        
                    
                    return Div(
                        Div(
                            H1("Pipe Cash - Personal Finance Assistant"),
                            Div(
                                Div(
                                    P(f"Logged in as: {user_email}"),
                                    P(f"Bank Connected: {'✅ Yes' if has_teller else '❌ No'}"),
                                ),
                                Div(
                                    Button("Logout", hx_post="/logout", hx_target="body"),
                                    Button("Connect Bank", hx_get="/connect-bank", hx_target="body") if not has_teller else None,
                                ),
                                cls="grid"
                            ),
                            Hr(),
                            Div(
                                H2("Ask a Question"),
                                Form(
                                    Textarea(
                                        name="query",
                                        placeholder="Ask about your finances... e.g., 'What did I spend on food last month?'",
                                        required=True,
                                        rows=3
                                    ),
                                    Button("Ask", type="submit"),
                                    hx_post="/ask",
                                    hx_target="#response",
                                    hx_indicator="#loading"
                                ),
                                Div(id="loading", cls="htmx-indicator", style="display:none")(
                                    P("Analyzing your finances...")
                                ),
                                Div(id="response"),
                                cls="grid"
                            ),
                            cls="container"
                        )
                    )
        except:
            pass
    
    return Div(
        Div(
            H1("Pipe Cash - Personal Finance Assistant"),
            Div(
                Article(
                    Header(H2("Login")),
                    Form(
                        Input(type="email", name="email", placeholder="Email", required=True),
                        Input(type="password", name="password", placeholder="Password", required=True),
                        Button("Login", type="submit"),
                        hx_post="/login",
                        hx_target="body"
                    ),
                    Footer(
                        P("Don't have an account? ", 
                          A("Register", href="/register"))
                    )
                ),
                cls="grid"
            ),
            cls="container"
        )
    )


@rt("/register")
def get():
    return Div(
        Div(
            H1("Register for Pipe Cash"),
            Article(
                Form(
                    Input(type="email", name="email", placeholder="Email", required=True),
                    Input(type="password", name="password", placeholder="Password", required=True),
                    Input(type="password", name="confirm_password", placeholder="Confirm Password", required=True),
                    Button("Register", type="submit"),
                    hx_post="/register",
                    hx_target="body"
                ),
                Footer(
                    P("Already have an account? ", 
                      A("Login", href="/"))
                )
            ),
            cls="container"
        )
    )


@rt("/login")
async def post(email: str, password: str):
    async with httpx.AsyncClient() as client:
        try:
            # Get token
            response = await client.post(
                f"{API_BASE_URL}/token",
                data={"username": email, "password": password}
            )
            response.raise_for_status()
            token_data = response.json()
            
            # Create response with JWT cookie
            response = RedirectResponse(url="/", status_code=303)
            response.set_cookie(
                key="access_token", 
                value=token_data["access_token"], 
                httponly=True, 
                max_age=86400,
                samesite="lax"
            )
            return response
            
        except httpx.HTTPStatusError:
            return Div(
                Div(
                    Article(
                        Header(H2("Login Failed")),
                        P("Invalid email or password"),
                        A("Try Again", href="/")
                    ),
                    cls="container"
                )
            )


@rt("/register") 
async def post(email: str, password: str, confirm_password: str):
    if password != confirm_password:
        return Div(
            Div(
                Article(
                    Header(H2("Registration Failed")),
                    P("Passwords do not match"),
                    A("Try Again", href="/register")
                ),
                cls="container"
            )
        )
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                f"{API_BASE_URL}/register",
                json={"email": email, "password": password}
            )
            response.raise_for_status()
            
            return Div(
                Div(
                    Article(
                        Header(H2("Registration Successful!")),
                        P(f"Account created for {email}"),
                        A("Login", href="/", cls="button")
                    ),
                    cls="container"
                )
            )
            
        except httpx.HTTPStatusError as e:
            return Div(
                Div(
                    Article(
                        Header(H2("Registration Failed")),
                        P(f"Error: {e.response.json().get('detail', 'Unknown error')}"),
                        A("Try Again", href="/register")
                    ),
                    cls="container"
                )
            )


@rt("/logout")
def post():
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie("access_token")
    return response


@rt("/ask")
async def post(request: Request, query: str):
    token = request.cookies.get("access_token")
    if not token:
        return P("Please login first", cls="error")
    
    headers = {"Authorization": f"Bearer {token}"}
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                f"{API_BASE_URL}/query",
                json={
                    "query": query,
                    "include_transactions": True,
                    "date_range_days": 30
                },
                headers=headers,
                timeout=30.0  # Longer timeout for AI processing
            )
            response.raise_for_status()
            result = response.json()
            
            # Create a unique ID for this response
            import time
            unique_id = f"markdown-content-{int(time.time() * 1000)}"
            
            # Create a div to hold the markdown content
            markdown_div = Div(
                id=unique_id,
                data_markdown=result["answer"]
            )
            
            # Add script to render markdown - use setTimeout to ensure DOM is ready
            markdown_script = Script(f"""
                setTimeout(() => {{
                    const content = document.getElementById('{unique_id}');
                    if (content) {{
                        const markdown = content.getAttribute('data-markdown');
                        if (markdown) {{
                            content.innerHTML = marked.parse(markdown);
                        }}
                    }}
                }}, 10);
            """)
            
            return Article(
                Header(H3("Answer")),
                markdown_div,
                markdown_script,
                Hr(),
                Details(
                    Summary("Analysis Details"),
                    P(f"Reasoning: {result.get('reasoning', 'N/A')}"),
                    P(f"Data analyzed: {result.get('data_used', {}).get('transactions_analyzed', 0)} transactions over {result.get('data_used', {}).get('date_range_days', 0)} days")
                )
            )
            
        except httpx.HTTPStatusError as e:
            error_detail = e.response.json().get('detail', 'Unknown error')
            if "connect your bank account" in error_detail:
                return Article(
                    Header(H3("Bank Connection Required")),
                    P("Please connect your bank account first."),
                    Button("Connect Bank Account", hx_get="/connect-bank", hx_target="#response")
                )
            return P(f"Error: {error_detail}", cls="error")
        except Exception as e:
            return P(f"Error: {str(e)}", cls="error")


@rt("/teller-callback")
async def post(request: Request):
    try:
        # Get JWT from cookie
        token = request.cookies.get("access_token")
        if not token:
            return {"error": "Not authenticated"}
        
        data = await request.json()
        logger.info(f"Teller callback received: {json.dumps(data, indent=2)}")
        
        enrollment_data = data.get('enrollment')
        user_email = data.get('email')
        
        # Get the stored nonce
        expected_nonce = getattr(app, 'nonces', {}).get(user_email)
        if not expected_nonce:
            return {"error": "No nonce found for user"}
        
        # Process the enrollment
        teller = TellerConnect()
        processed_data = teller.process_enrollment(enrollment_data, expected_nonce)
        logger.info(f"Processed data: {processed_data}")
        
        # Send to backend API to save
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{API_BASE_URL}/teller/callback",
                json={
                    "access_token": processed_data["access_token"],
                    "enrollment_id": processed_data["enrollment_id"],
                    "institution_name": processed_data["institution_name"]
                },
                headers=headers
            )
            response.raise_for_status()
            
        return {"success": True, "message": "Bank account connected"}
        
    except Exception as e:
        return {"error": str(e)}


@rt("/connect-bank")
async def get(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return P("Please login first", cls="error")
    
    # Generate nonce for this session
    teller = TellerConnect()
    nonce = teller.generate_nonce()
    
    # Get user email from API
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/me", headers=headers)
        user_data = response.json()
        user_email = user_data.get("email")
    
    # Store nonce temporarily (in production, use a proper cache)
    if not hasattr(app, 'nonces'):
        app.nonces = {}
    app.nonces[user_email] = nonce
    
    # Get Teller configuration
    config = teller.get_connect_config(user_email, nonce)
    
    # Create the Teller Connect page
    return Div(
        Article(
            Header(H3("Connect Your Bank Account")),
            P("Click the button below to securely connect your bank account:"),
            Button(
                "Connect Bank Account",
                id="connect-button",
                cls="button primary"
            ),
            Div(id="connect-status"),
        ),
        # Include Teller Connect script - use production CDN for both environments
        Script(src="https://cdn.teller.io/connect/connect.js"),
        # Include our custom script with error handling
        Script(f"""
            // Wait for Teller Connect to load
            function initTellerConnect() {{
                if (typeof TellerConnect === 'undefined') {{
                    console.error('TellerConnect not loaded');
                    document.getElementById('connect-status').innerHTML = 
                        '<div class="notice error"><p>❌ Error loading Teller Connect. Please try again.</p></div>';
                    return;
                }}
                
                const config = {{
                    applicationId: '{config['application_id']}',
                    environment: '{config['environment']}',
                    nonce: '{config['nonce']}',
                    onSuccess: function(enrollment) {{
                        console.log('Success!', enrollment);
                        // Send enrollment data to our backend
                        fetch('/teller-callback', {{
                            method: 'POST',
                            headers: {{
                                'Content-Type': 'application/json',
                            }},
                            body: JSON.stringify({{
                                enrollment: enrollment,
                                email: '{user_email}'
                            }})
                        }})
                        .then(response => response.json())
                        .then(data => {{
                            document.getElementById('connect-status').innerHTML = 
                                '<div class="notice success"><p>✅ Bank account connected successfully!</p></div>';
                            setTimeout(() => window.location.href = '/', 2000);
                        }})
                        .catch(error => {{
                            document.getElementById('connect-status').innerHTML = 
                                '<div class="notice error"><p>❌ Error saving connection: ' + error + '</p></div>';
                        }});
                    }},
                    onExit: function() {{
                        console.log('User exited Connect');
                    }}
                }};
                
                const connect = TellerConnect.setup(config);
                connect.open();
            }}
            
            document.getElementById('connect-button').addEventListener('click', function() {{
                initTellerConnect();
            }});
            
            // Also check if TellerConnect is available on page load
            window.addEventListener('load', function() {{
                if (typeof TellerConnect === 'undefined') {{
                    console.error('TellerConnect failed to load');
                }}
            }});
        """)
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app, 
        host=os.getenv("APP_HOST", "0.0.0.0"), 
        port=int(os.getenv("APP_PORT", 8001))
    )