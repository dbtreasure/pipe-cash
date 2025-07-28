// Teller Connect Integration
function initTellerConnect(applicationId, environment, nonce, onSuccess, onExit) {
    // This function will be called when Teller Connect JS is loaded
    const config = {
        applicationId: applicationId,
        environment: environment || 'sandbox',
        nonce: nonce,
        onSuccess: function(enrollment) {
            console.log('Teller Connect Success:', enrollment);
            // enrollment contains:
            // - accessToken: The token to access user's financial data
            // - user.id: Teller user ID
            // - enrollment.id: Enrollment ID
            // - enrollment.institution.name: Bank name
            // - signatures: Array of signatures for verification
            onSuccess(enrollment);
        },
        onExit: function(error) {
            console.log('Teller Connect Exit:', error);
            if (onExit) onExit(error);
        }
    };
    
    // Create and open Teller Connect
    const tellerConnect = TellerConnect.create(config);
    tellerConnect.open();
    
    return tellerConnect;
}

// Helper to generate a secure nonce
function generateNonce() {
    const array = new Uint8Array(32);
    crypto.getRandomValues(array);
    return Array.from(array, byte => byte.toString(16).padStart(2, '0')).join('');
}