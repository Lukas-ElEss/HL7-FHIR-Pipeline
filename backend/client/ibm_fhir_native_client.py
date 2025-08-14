"""
IBM FHIR Server Native Client

This client uses the IBM FHIR Server's built-in Client API to avoid SSL certificate issues.
The server provides a native Java-based FHIR client that we can access via HTTP endpoints.

Reference: https://linuxforhealth.github.io/FHIR/guides/FHIRServerUsersGuide/#47-fhir-client-api
"""

import requests
import json
import logging
from typing import Dict, Optional, Any
from urllib.parse import urljoin

logger = logging.getLogger(__name__)

class IBMFHIRNativeClient:
    """
    IBM FHIR Native Client mit erweiterten Funktionen für Validation und Error Handling.
    """
    
    def __init__(self, base_url: str, username: str, password: str, verify_ssl: bool = True, tenant_id: Optional[str] = None):
        """
        Initialisiert den IBM FHIR Native Client.
        
        Args:
            base_url: FHIR Server Base URL
            username: Benutzername für Authentifizierung
            password: Passwort für Authentifizierung
            verify_ssl: SSL-Zertifikat validieren
            tenant_id: Optionaler Tenant-ID für Multi-Tenant-Systeme
        """
        self.base_url = base_url.rstrip('/')
        self.username = username
        self.password = password
        self.verify_ssl = verify_ssl
        self.tenant_id = tenant_id
        self.session = requests.Session()
        self.session.auth = (username, password)
        self.session.verify = verify_ssl
        
        # Set default headers
        self.session.headers.update({
            'Content-Type': 'application/fhir+json',
            'Accept': 'application/fhir+json'
        })
        
        if tenant_id:
            self.session.headers['X-FHIR-TENANT-ID'] = tenant_id
    
    def test_connection(self) -> bool:
        """
        Testet die Verbindung zum FHIR Server.
        
        Returns:
            bool: True wenn Verbindung erfolgreich, sonst False
        """
        try:
            # Try to access the server's capability statement
            response = self.session.get(
                urljoin(self.base_url, 'metadata'),
                timeout=10
            )
            return response.status_code == 200
        except Exception as e:
            logger.error(f"Connection test failed: {e}")
            return False
    
    def validate_bundle(self, bundle: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Validiert einen FHIR Bundle mit dem $validate-Operation.
        
        Args:
            bundle: FHIR Bundle zur Validierung
            
        Returns:
            Optional[Dict]: Validierungsergebnis oder None wenn nicht unterstützt
        """
        try:
            validation_url = urljoin(self.base_url, 'Bundle/$validate')
            
            response = self.session.post(
                validation_url,
                json=bundle,
                timeout=30
            )
            
            if response.status_code == 200:
                # Validation successful
                return {
                    "valid": True,
                    "issues": []
                }
            elif response.status_code == 400:
                # Validation failed - parse issues
                try:
                    result = response.json()
                    return {
                        "valid": False,
                        "issues": result.get('issue', []),
                        "resourceType": result.get('resourceType', 'OperationOutcome')
                    }
                except:
                    return {
                        "valid": False,
                        "issues": [{"diagnostics": "Failed to parse validation response"}]
                    }
            else:
                # Server doesn't support $validate or other error
                logger.warning(f"Bundle validation not supported (status: {response.status_code})")
                return None
                
        except Exception as e:
            logger.warning(f"Bundle validation failed: {e}")
            return None
    
    def validate_resource(self, resource: Dict[str, Any], resource_type: str) -> Optional[Dict[str, Any]]:
        """
        Validiert eine einzelne FHIR-Ressource.
        
        Args:
            resource: FHIR Resource zur Validierung
            resource_type: Typ der Resource
            
        Returns:
            Optional[Dict]: Validierungsergebnis oder None wenn nicht unterstützt
        """
        try:
            validation_url = urljoin(self.base_url, f'{resource_type}/$validate')
            
            response = self.session.post(
                validation_url,
                json=resource,
                timeout=30
            )
            
            if response.status_code == 200:
                return {"valid": True, "issues": []}
            elif response.status_code == 400:
                try:
                    result = response.json()
                    return {
                        "valid": False,
                        "issues": result.get('issue', [])
                    }
                except:
                    return {
                        "valid": False,
                        "issues": [{"diagnostics": "Failed to parse validation response"}]
                    }
            else:
                return None
                
        except Exception as e:
            logger.warning(f"Resource validation failed: {e}")
            return None
    
    def create_transaction_bundle(self, bundle: Dict[str, Any]) -> requests.Response:
        """
        Sendet einen FHIR Transaction Bundle an den Server.
        
        Args:
            bundle: FHIR Transaction Bundle
            
        Returns:
            requests.Response: Server-Antwort
            
        Raises:
            requests.RequestException: Bei Netzwerk- oder Server-Fehlern
        """
        try:
            # Validate bundle structure
            if not self._validate_bundle_structure(bundle):
                raise ValueError("Invalid bundle structure")
            
            response = self.session.post(
                self.base_url,
                json=bundle,
                timeout=60  # Longer timeout for transaction bundles
            )
            
            # Log response details
            logger.info(f"Bundle submission response: {response.status_code}")
            if response.status_code >= 400:
                logger.error(f"Bundle submission failed: {response.text[:500]}")
            
            return response
            
        except requests.RequestException as e:
            logger.error(f"Network error during bundle submission: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error during bundle submission: {e}")
            raise
    
    def _validate_bundle_structure(self, bundle: Dict[str, Any]) -> bool:
        """
        Validiert die grundlegende Bundle-Struktur.
        
        Args:
            bundle: Bundle zur Validierung
            
        Returns:
            bool: True wenn Struktur gültig, sonst False
        """
        try:
            # Check required fields
            if bundle.get('resourceType') != 'Bundle':
                logger.error("Bundle must have resourceType 'Bundle'")
                return False
            
            if bundle.get('type') != 'transaction':
                logger.error("Bundle must have type 'transaction'")
                return False
            
            entries = bundle.get('entry', [])
            if not entries:
                logger.error("Bundle must have at least one entry")
                return False
            
            # Validate each entry
            for i, entry in enumerate(entries):
                if not self._validate_bundle_entry(entry, i):
                    return False
            
            return True
            
        except Exception as e:
            logger.error(f"Bundle structure validation failed: {e}")
            return False
    
    def _validate_bundle_entry(self, entry: Dict[str, Any], index: int) -> bool:
        """
        Validiert einen einzelnen Bundle-Eintrag.
        
        Args:
            entry: Bundle-Eintrag zur Validierung
            index: Index des Eintrags für Fehlermeldungen
            
        Returns:
            bool: True wenn Eintrag gültig, sonst False
        """
        try:
            # Check required fields
            if 'resource' not in entry:
                logger.error(f"Entry {index}: Missing 'resource' field")
                return False
            
            if 'request' not in entry:
                logger.error(f"Entry {index}: Missing 'request' field")
                return False
            
            request = entry['request']
            if 'method' not in request:
                logger.error(f"Entry {index}: Missing 'request.method' field")
                return False
            
            if 'url' not in request:
                logger.error(f"Entry {index}: Missing 'request.url' field")
                return False
            
            # Validate resource
            resource = entry['resource']
            if 'resourceType' not in resource:
                logger.error(f"Entry {index}: Resource missing 'resourceType' field")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Entry {index} validation failed: {e}")
            return False
    
    def search_resource(self, resource_type: str, search_params: Dict[str, str]) -> Optional[Dict[str, Any]]:
        """
        Sucht nach FHIR-Ressourcen.
        
        Args:
            resource_type: Typ der zu suchenden Resource
            search_params: Suchparameter
            
        Returns:
            Optional[Dict]: Suchergebnis oder None bei Fehler
        """
        try:
            search_url = urljoin(self.base_url, resource_type)
            
            response = self.session.get(
                search_url,
                params=search_params,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.warning(f"Search failed for {resource_type}: {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"Search failed for {resource_type}: {e}")
            return None
    
    def get_resource(self, resource_type: str, resource_id: str) -> Optional[Dict[str, Any]]:
        """
        Holt eine spezifische FHIR-Ressource ab.
        
        Args:
            resource_type: Typ der Resource
            resource_id: ID der Resource
            
        Returns:
            Optional[Dict]: Resource oder None bei Fehler
        """
        try:
            resource_url = urljoin(self.base_url, f'{resource_type}/{resource_id}')
            
            response = self.session.get(
                resource_url,
                timeout=30
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                logger.warning(f"Get failed for {resource_type}/{resource_id}: {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"Get failed for {resource_type}/{resource_id}: {e}")
            return None
    
    def close(self):
        """Schließt die Session."""
        if self.session:
            self.session.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def create_ibm_fhir_native_client(base_url: Optional[str] = None, 
                                 username: Optional[str] = None,
                                 password: Optional[str] = None,
                                 verify_ssl: Optional[bool] = None) -> IBMFHIRNativeClient:
    """
    Create an IBM FHIR Native Client with configuration from environment or defaults.
    
    Args:
        base_url: FHIR server base URL (defaults to config)
        username: Username for Basic Auth (defaults to config)
        password: Password for Basic Auth (defaults to config)
        verify_ssl: SSL verification (defaults to config)
        
    Returns:
        Configured IBM FHIR Native Client
    """
    # Try to import config, fall back to defaults if not available
    try:
        from config import FHIR_SERVER_URL, FHIR_USERNAME, FHIR_PASSWORD, FHIR_VERIFY_SSL
        base_url = base_url or FHIR_SERVER_URL
        username = username or FHIR_USERNAME
        password = password or FHIR_PASSWORD
        if verify_ssl is None:
            verify_ssl = FHIR_VERIFY_SSL
    except ImportError:
        # Fall back to defaults if config not available
        base_url = base_url or 'https://192.168.56.1:9443/fhir-server/api/v4'
        username = username or 'fhiruser'
        password = password or 'change-password'
        if verify_ssl is None:
            verify_ssl = False  # Default to False for self-signed certificates
    
    # Create client
    client = IBMFHIRNativeClient(
        base_url=base_url,
        username=username,
        password=password,
        verify_ssl=verify_ssl
    )
    
    return client
