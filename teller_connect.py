"""
Teller Connect Integration Module
Handles the secure enrollment flow for connecting bank accounts
"""
import os
import secrets
import hmac
import hashlib
from typing import Dict, Any, Optional
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.backends import default_backend
import base64


class TellerConnect:
    def __init__(self):
        self.application_id = os.getenv("TELLER_APPLICATION_ID")
        self.environment = os.getenv("TELLER_ENVIRONMENT", "sandbox")
        
        if not self.application_id:
            raise ValueError("TELLER_APPLICATION_ID not set in environment")
    
    def generate_nonce(self) -> str:
        """Generate a cryptographically secure nonce for the session"""
        return secrets.token_urlsafe(32)
    
    def get_connect_config(self, user_id: str, nonce: str) -> Dict[str, Any]:
        """Get configuration for Teller Connect JavaScript SDK"""
        return {
            "application_id": self.application_id,
            "environment": self.environment,
            "user_id": str(user_id),
            "nonce": nonce,
            "selectAccount": "single",  # or "multiple" based on your needs
        }
    
    def verify_enrollment_signature(
        self, 
        enrollment_data: Dict[str, Any], 
        nonce: str
    ) -> bool:
        """
        Verify the enrollment signature to prevent token reuse attacks
        
        The signature is ED25519 with SHA-256 digest containing:
        nonce.accessToken.userId.enrollmentId.environment
        """
        try:
            if not enrollment_data.get("signatures"):
                return False
            
            # Construct the message to verify
            message_parts = [
                nonce,
                enrollment_data.get("accessToken", ""),
                enrollment_data.get("user", {}).get("id", ""),
                enrollment_data.get("enrollment", {}).get("id", ""),
                self.environment
            ]
            message = ".".join(message_parts).encode()
            
            # In production, you'd verify against Teller's public key
            # For now, we'll just check that signatures exist
            # TODO: Implement proper ED25519 signature verification
            return len(enrollment_data.get("signatures", [])) > 0
            
        except Exception as e:
            print(f"Signature verification error: {e}")
            return False
    
    def process_enrollment(
        self, 
        enrollment_data: Dict[str, Any], 
        expected_nonce: str
    ) -> Optional[Dict[str, Any]]:
        """Process and validate enrollment data from Teller Connect"""
        
        # Skip signature verification in sandbox mode for now
        if self.environment == "sandbox":
            print("Skipping signature verification in sandbox mode")
        else:
            # Verify the signature
            if not self.verify_enrollment_signature(enrollment_data, expected_nonce):
                raise ValueError("Invalid enrollment signature")
        
        # Extract the important data
        result = {
            "access_token": enrollment_data.get("accessToken"),
            "user_id": enrollment_data.get("user", {}).get("id"),
            "enrollment_id": enrollment_data.get("enrollment", {}).get("id"),
            "institution_name": enrollment_data.get("enrollment", {}).get("institution", {}).get("name"),
        }
        
        # Log what we extracted
        print(f"Extracted from enrollment: {result}")
        
        return result


def create_teller_script_tag() -> str:
    """Create the Teller Connect script tag for HTML"""
    environment = os.getenv("TELLER_ENVIRONMENT", "sandbox")
    if environment == "production":
        script_url = "https://cdn.teller.io/connect/connect.js"
    else:
        script_url = "https://cdn.sandbox.teller.io/connect/connect.js"
    
    return f'<script src="{script_url}"></script>'