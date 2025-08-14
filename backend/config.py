"""
Configuration file for the HL7-FHIR Pipeline
"""

import os

# FHIR Server Configuration - Updated for IBM FHIR Server
FHIR_SERVER_URL = os.getenv('FHIR_SERVER_URL', 'https://192.168.56.1:9443/fhir-server/api/v4')
FHIR_AUTHORIZATION = os.getenv('FHIR_AUTHORIZATION', '')
FHIR_EXTRA_HEADERS = {}

# IBM FHIR Server Authentication (default user from documentation)
FHIR_USERNAME = os.getenv('FHIR_USERNAME', 'fhiruser')
FHIR_PASSWORD = os.getenv('FHIR_PASSWORD', 'change-password')  # Default password from IBM docs
FHIR_BASIC_AUTH = os.getenv('FHIR_BASIC_AUTH', 'true').lower() == 'true'  # Enable Basic Auth

# SSL Configuration for IBM FHIR Server
FHIR_VERIFY_SSL = os.getenv('FHIR_VERIFY_SSL', 'false').lower() == 'true'  # Default to False for testing
FHIR_SSL_CERT_PATH = os.getenv('FHIR_SSL_CERT_PATH', 'ibm_fhir_server.crt')  # Path to IBM FHIR Server certificate

# Pipeline Configuration
PIPELINE_LOG_LEVEL = os.getenv('PIPELINE_LOG_LEVEL', 'INFO')
