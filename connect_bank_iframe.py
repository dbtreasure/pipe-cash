# Alternative implementation using iframe approach
@rt("/connect-bank-iframe")
def get(session: str = None):
    if not session or session not in sessions:
        return P("Please login first", cls="error")
    
    # Generate the Teller Connect URL
    teller = TellerConnect()
    config = teller.get_connect_config(sessions[session].get('email'), "")
    
    # Build the Connect URL with parameters
    connect_url = f"https://teller.io/connect/{config['application_id']}"
    if config['environment'] == 'sandbox':
        connect_url = f"https://sandbox.teller.io/connect/{config['application_id']}"
    
    return Div(
        Article(
            Header(H3("Connect Your Bank Account")),
            P("Use the form below to connect your bank account:"),
            # Iframe approach
            Iframe(
                src=connect_url,
                width="100%",
                height="600px",
                style="border: none; border-radius: 8px;"
            ),
            P("After connecting, ", 
              A("click here to continue", href=f"/?session={session}"),
              cls="text-muted")
        )
    )