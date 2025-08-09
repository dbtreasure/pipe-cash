import os
import logging
from fasthtml.common import *
import httpx
from dotenv import load_dotenv
import json
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response, StreamingResponse
from teller_connect import TellerConnect, create_teller_script_tag
import uuid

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
                                # Cached mode section
                                Div(
                                    id="cached-mode",
                                    style="background: #f0f0f0; padding: 1rem; border-radius: 8px; margin-bottom: 1rem;",
                                )(
                                    H4("Fast Mode (Pre-cached Data)"),
                                    P("Pre-load all your financial data for instant responses:", style="font-size: 0.9em;"),
                                    Div(
                                        Button(
                                            "Pre-load Data",
                                            id="prefetch-btn",
                                            hx_post="/prefetch-data",
                                            hx_target="#cache-status",
                                            style="margin-right: 1rem;"
                                        ),
                                        Span(id="cache-status", style="font-size: 0.9em;"),
                                    ),
                                ),
                                Form(
                                    Textarea(
                                        name="query",
                                        id="query-input",
                                        placeholder="Ask about your finances... e.g., 'What did I spend on food last month?'",
                                        required=True,
                                        rows=3
                                    ),
                                    Div(
                                        Button("Ask (Live Data)", type="submit", name="mode", value="live", style="margin-right: 1rem;"),
                                        Button(
                                            "Ask (Cached Data)", 
                                            type="submit", 
                                            name="mode", 
                                            value="cached",
                                            id="cached-submit",
                                            disabled=True,
                                            style="opacity: 0.5;"
                                        ),
                                        Button(
                                            "Ask (Streaming)", 
                                            type="submit", 
                                            name="mode", 
                                            value="stream",
                                            style="background-color: #059862;"
                                        ),
                                    ),
                                    hx_post="/ask",
                                    hx_target="#response",
                                    hx_indicator="#loading"
                                ),
                                Div(id="loading", cls="htmx-indicator", style="display:none")(
                                    P("Analyzing your finances..."),
                                    P("This may take up to 2 minutes if generating visualizations", style="font-size: 0.9em; color: #666;")
                                ),
                                Div(id="response"),
                                cls="grid"
                            ),
                            cls="container"
                        ),
                        Script("""
                            async function streamQuery() {
                                const queryInput = document.querySelector('textarea[name="query"]');
                                const responseDiv = document.getElementById('response');
                                const loadingDiv = document.getElementById('loading');
                                
                                if (!queryInput.value) {
                                    alert('Please enter a question');
                                    return;
                                }
                                
                                // Show loading
                                loadingDiv.style.display = 'block';
                                responseDiv.innerHTML = '';
                                
                                // Get auth token from cookie
                                const token = document.cookie
                                    .split('; ')
                                    .find(row => row.startsWith('access_token='))
                                    ?.split('=')[1];
                                
                                if (!token) {
                                    responseDiv.innerHTML = '<p class="error">Please login first</p>';
                                    loadingDiv.style.display = 'none';
                                    return;
                                }
                                
                                try {
                                    const response = await fetch('http://localhost:8100/query-stream', {
                                        method: 'POST',
                                        headers: {
                                            'Content-Type': 'application/json',
                                            'Authorization': `Bearer ${token}`
                                        },
                                        body: JSON.stringify({
                                            query: queryInput.value,
                                            include_transactions: true,
                                            date_range_days: 30
                                        })
                                    });
                                    
                                    if (!response.ok) {
                                        throw new Error(`HTTP error! status: ${response.status}`);
                                    }
                                    
                                    const reader = response.body.getReader();
                                    const decoder = new TextDecoder();
                                    let buffer = '';
                                    let contentDiv = null;
                                    let plotDiv = null;
                                    
                                    while (true) {
                                        const { done, value } = await reader.read();
                                        if (done) break;
                                        
                                        buffer += decoder.decode(value, { stream: true });
                                        const lines = buffer.split('\\n');
                                        buffer = lines.pop() || '';
                                        
                                        for (const line of lines) {
                                            if (line.startsWith('data: ')) {
                                                try {
                                                    const data = JSON.parse(line.slice(6));
                                                    
                                                    if (data.type === 'status') {
                                                        loadingDiv.innerHTML = `<p>${data.message}</p>`;
                                                    } else if (data.type === 'content') {
                                                        if (!contentDiv) {
                                                            loadingDiv.style.display = 'none';
                                                            responseDiv.innerHTML = '<article><header><h3>Answer</h3></header><div id="stream-content"></div></article>';
                                                            contentDiv = document.getElementById('stream-content');
                                                        }
                                                        // Use marked to render markdown as we stream
                                                        contentDiv.innerHTML = marked.parse(contentDiv.textContent + data.text);
                                                    } else if (data.type === 'tool_use') {
                                                        loadingDiv.innerHTML = `<p>Using tool: ${data.tool}...</p>`;
                                                    } else if (data.type === 'plot') {
                                                        if (!plotDiv) {
                                                            plotDiv = document.createElement('div');
                                                            plotDiv.style.textAlign = 'center';
                                                            plotDiv.style.marginTop = '1rem';
                                                            responseDiv.querySelector('article').appendChild(plotDiv);
                                                        }
                                                        plotDiv.innerHTML = `<img src="http://localhost:8100/static/plots/${data.filename}" alt="Financial Visualization" style="max-width: 100%; height: auto;">`;
                                                    } else if (data.type === 'complete') {
                                                        loadingDiv.style.display = 'none';
                                                    } else if (data.type === 'error') {
                                                        responseDiv.innerHTML = `<p class="error">Error: ${data.message}</p>`;
                                                        loadingDiv.style.display = 'none';
                                                    }
                                                } catch (e) {
                                                    console.error('Error parsing SSE data:', e);
                                                }
                                            }
                                        }
                                    }
                                } catch (error) {
                                    responseDiv.innerHTML = `<p class="error">Error: ${error.message}</p>`;
                                    loadingDiv.style.display = 'none';
                                }
                            }
                        """)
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


@rt("/prefetch-data")
async def post(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return P("Please login first", cls="error")
    
    headers = {"Authorization": f"Bearer {token}"}
    
    async with httpx.AsyncClient() as client:
        try:
            # Call the prefetch endpoint
            response = await client.post(
                f"{API_BASE_URL}/prefetch-financial-data",
                headers=headers,
                timeout=60.0  # Longer timeout for fetching all data
            )
            response.raise_for_status()
            result = response.json()
            
            # Store session ID in cookie and return status
            session_id = result["session_id"]
            
            # Create response with cookie
            html_response = Div(
                P(f"✅ Data pre-loaded! ({result['accounts']} accounts, {result['transactions']} transactions)", 
                  style="color: green; font-weight: bold;"),
                Script(f"""
                    // Enable cached submit button
                    document.getElementById('cached-submit').disabled = false;
                    document.getElementById('cached-submit').style.opacity = '1';
                    // Store session ID in cookie
                    document.cookie = 'financial_session_id={session_id}; max-age={result["expires_in_seconds"]}; path=/';
                """)
            )
            
            return html_response
            
        except httpx.HTTPStatusError as e:
            error_detail = e.response.json().get('detail', 'Unknown error')
            return P(f"❌ Error: {error_detail}", style="color: red;")
        except Exception as e:
            return P(f"❌ Error: {str(e)}", style="color: red;")


@rt("/ask")
async def post(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return P("Please login first", cls="error")
    
    # Parse form data
    form_data = await request.form()
    query = form_data.get("query")
    mode = form_data.get("mode", "live")
    
    # Handle streaming mode differently
    if mode == "stream":
        # Create a unique ID for this stream
        stream_id = str(uuid.uuid4())[:8]
        
        # Return HTML with EventSource
        return Div(
            Article(
                Header(H3("Answer"), Span("🔄 Streaming", style="font-size: 0.8em; margin-left: 1rem; color: green;")),
                Div(id=f"stream-content-{stream_id}"),
                Div(id=f"stream-plot-{stream_id}", style="text-align: center; margin-top: 1rem;"),
            ),
            Script(f"""
                const eventSource = new EventSource('/stream-query?query=' + encodeURIComponent({json.dumps(query)}));
                const contentDiv = document.getElementById('stream-content-{stream_id}');
                const plotDiv = document.getElementById('stream-plot-{stream_id}');
                const loadingDiv = document.getElementById('loading');
                
                let fullContent = '';
                
                eventSource.onmessage = function(event) {{
                    const data = JSON.parse(event.data);
                    
                    if (data.type === 'status') {{
                        loadingDiv.innerHTML = '<p>' + data.message + '</p>';
                        loadingDiv.style.display = 'block';
                    }} else if (data.type === 'content') {{
                        loadingDiv.style.display = 'none';
                        fullContent += data.text;
                        contentDiv.innerHTML = marked.parse(fullContent);
                    }} else if (data.type === 'tool_use') {{
                        loadingDiv.innerHTML = '<p>Using tool: ' + data.tool + '...</p>';
                        loadingDiv.style.display = 'block';
                    }} else if (data.type === 'plot') {{
                        plotDiv.innerHTML = '<img src="{API_BASE_URL}/static/plots/' + data.filename + '" alt="Financial Visualization" style="max-width: 100%; height: auto;">';
                    }} else if (data.type === 'complete') {{
                        eventSource.close();
                        loadingDiv.style.display = 'none';
                    }} else if (data.type === 'error') {{
                        contentDiv.innerHTML = '<p class="error">Error: ' + data.message + '</p>';
                        eventSource.close();
                        loadingDiv.style.display = 'none';
                    }}
                }};
                
                eventSource.onerror = function(error) {{
                    console.error('EventSource error:', error);
                    // Don't close immediately - let it retry
                    if (event.readyState === EventSource.CLOSED) {{
                        console.log('EventSource closed');
                        loadingDiv.style.display = 'none';
                        if (contentDiv.innerHTML === '') {{
                            contentDiv.innerHTML = '<p class="error">Connection closed. Please try again.</p>';
                        }}
                    }}
                }};
                
                // Log all events for debugging
                eventSource.addEventListener('message', function(event) {{
                    console.log('SSE message:', event.data);
                }});
            """)
        )
    
    headers = {"Authorization": f"Bearer {token}"}
    
    async with httpx.AsyncClient() as client:
        try:
            # Check if using cached mode
            if mode == "cached":
                # Get session ID from request state or cookie
                session_id = request.cookies.get("financial_session_id")
                if not session_id:
                    return Article(
                        Header(H3("No Cached Data")),
                        P("Please pre-load data first using the 'Pre-load Data' button."),
                    )
                
                response = await client.post(
                    f"{API_BASE_URL}/query-cached?session_id={session_id}",
                    json={
                        "query": query,
                        "include_transactions": True,
                        "date_range_days": 90
                    },
                    headers=headers,
                    timeout=120.0  # Increased timeout for visualization generation
                )
            else:
                # Use live data
                response = await client.post(
                    f"{API_BASE_URL}/query",
                    json={
                        "query": query,
                        "include_transactions": True,
                        "date_range_days": 30
                    },
                    headers=headers,
                    timeout=120.0  # Increased timeout for visualization generation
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
            
            # Check if cached data was used
            is_cached = result.get('data_used', {}).get('cached', False)
            data_source = "🚀 Cached Data" if is_cached else "🔄 Live Data"
            
            # Check if a plot was generated
            plot_element = None
            if result.get("plot"):
                plot_url = f"{API_BASE_URL}/static/plots/{result['plot']}"
                plot_element = Div(
                    Img(src=plot_url, alt="Financial Data Visualization", style="max-width: 100%; height: auto; margin-top: 1rem;"),
                    style="text-align: center;"
                )
            
            return Article(
                Header(
                    H3("Answer"),
                    Span(data_source, style=f"font-size: 0.8em; margin-left: 1rem; color: {'green' if is_cached else 'blue'};")
                ),
                markdown_div,
                markdown_script,
                plot_element if plot_element else None,
                Hr(),
                Details(
                    Summary("Analysis Details"),
                    P(f"Reasoning: {result.get('reasoning', 'N/A')}"),
                    P(f"Data analyzed: {result.get('data_used', {}).get('transactions_analyzed', 0)} transactions over {result.get('data_used', {}).get('date_range_days', 0)} days"),
                    P(f"Data source: {data_source}")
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


@rt("/stream-query")
async def get(request: Request):
    """Stream query responses using Server-Sent Events"""
    # Get token from cookie
    token = request.cookies.get("access_token")
    query_text = request.query_params.get("query")
    
    if not token:
        async def error_stream():
            yield f"data: {json.dumps({'type': 'error', 'message': 'Please login first'})}\n\n"
        return StreamingResponse(error_stream(), media_type="text/event-stream")
    
    if not query_text:
        async def error_stream():
            yield f"data: {json.dumps({'type': 'error', 'message': 'Missing query'})}\n\n"
        return StreamingResponse(error_stream(), media_type="text/event-stream")
    
    async def event_stream():
        async with httpx.AsyncClient() as client:
            try:
                # Forward the streaming request to the API
                async with client.stream(
                    'POST',
                    f"{API_BASE_URL}/query-stream",
                    headers={"Authorization": f"Bearer {token}"},
                    json={
                        "query": query_text,
                        "include_transactions": True,
                        "date_range_days": 30
                    },
                    timeout=300.0
                ) as response:
                    async for chunk in response.aiter_text():
                        yield chunk
            except Exception as e:
                logger.error(f"Stream error: {str(e)}")
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
    
    return StreamingResponse(event_stream(), media_type="text/event-stream")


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