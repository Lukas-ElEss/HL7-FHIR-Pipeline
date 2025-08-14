import uuid
from client.ibm_fhir_native_client import IBMFHIRNativeClient
from config import FHIR_SERVER_URL, FHIR_USERNAME, FHIR_PASSWORD, FHIR_VERIFY_SSL
from typing import Dict, Optional, List, Any
import time
import json

class HL7Pipeline:
    @staticmethod
    def process(hl7_message):
        """
        Verarbeitet HL7-Nachrichten und konvertiert sie in FHIR-Ressourcen.
        
        Args:
            hl7_message (str): HL7-Nachricht
            
        Returns:
            dict: Verarbeitungsergebnis mit Trace-ID und erstellten Ressourcen
        """
        from parser.hl7_parser import parse_hl7_message
        from mapper.fhir_mapper import process_message, MappingRegistry
        from app.logging import log_to_db
        import json
        
        trace_id = str(uuid.uuid4())
        
        log_to_db("pipeline_started", f"Processing HL7 message with trace_id: {trace_id}", trace_id)
        
        log_to_db("raw_hl7_received", hl7_message, trace_id)
        
        try:
            parsed_hl7 = parse_hl7_message(hl7_message, trace_id)
            log_to_db("hl7_parsed", str(parsed_hl7), trace_id)
        except Exception as e:
            log_to_db("hl7_parse_error", str(e), trace_id)
            return {
                "trace_id": trace_id,
                "status": "error",
                "error_type": "HL7_PARSE_ERROR",
                "error_message": str(e),
                "http_status": 400
            }
        
        log_to_db("mapping_started", "Starting FHIR mapping process", trace_id)
        
        try:
            registry = MappingRegistry()
            # Get mapped FHIR resources from mapper (no server communication)
            mapping_result = process_message(parsed_hl7, registry, trace_id)
            
            # Extract FHIR resources from mapping result
            fhir_resources = mapping_result.get("fhir_resources", [])
            
            if not fhir_resources:
                log_to_db("mapping_error", "No FHIR resources created by mapper", trace_id)
                return {
                    "trace_id": trace_id,
                    "fhir_resources": 0,
                    "resource_ids": {},
                    "created_resources": [],
                    "status": "error",
                    "error_type": "MAPPING_ERROR",
                    "error_message": "No FHIR resources created by mapper",
                    "http_status": 400
                }
            
            log_to_db("mapping_completed", f"Successfully mapped to {len(fhir_resources)} FHIR resources", trace_id)
            
            # Now use FHIR client to send resources to server
            log_to_db("fhir_client_started", "Starting FHIR client communication", trace_id)
            
            try:
                # Initialize IBM FHIR Native Client
                fhir_client = IBMFHIRNativeClient(
                    base_url=FHIR_SERVER_URL,
                    username=FHIR_USERNAME,
                    password=FHIR_PASSWORD,
                    verify_ssl=FHIR_VERIFY_SSL
                )
                
                # Test connection first
                if not fhir_client.test_connection():
                    raise Exception("Failed to connect to FHIR server")
                
                log_to_db("fhir_connection_success", "Successfully connected to FHIR server", trace_id)
                
                # Create transaction bundle with proper local references
                bundle = HL7Pipeline._create_fhir_compliant_bundle(fhir_resources, trace_id)
                
                log_to_db("fhir_bundle_created", f"Created FHIR-compliant bundle with {len(bundle['entry'])} entries", trace_id)

                # DEBUG: Log the complete bundle structure
                print("=" * 80)
                print("🔍 FHIR-COMPLIANT BUNDLE STRUCTURE ANALYSIS:")
                print("=" * 80)
                for i, entry in enumerate(bundle["entry"]):
                    resource = entry["resource"]
                    resource_type = resource.get("resourceType")
                    print(f"\n📦 Entry {i}: {resource_type}")
                    print(f"   fullUrl: {entry['fullUrl']}")
                    print(f"   request.method: {entry['request']['method']}")
                    print(f"   request.url: {entry['request']['url']}")
                    if 'ifNoneExist' in entry['request']:
                        print(f"   request.ifNoneExist: {entry['request']['ifNoneExist']}")
                    else:
                        print(f"   request.ifNoneExist: NOT SET")
                    
                    # Log key fields for duplicate detection
                    if resource_type == 'Patient':
                        identifiers = resource.get('identifier', [])
                        if identifiers:
                            print(f"   Patient identifiers: {identifiers}")
                    
                    elif resource_type == 'Encounter':
                        visit_number = resource.get('identifier', [{}])[0].get('value', 'N/A') if resource.get('identifier') else 'N/A'
                        print(f"   Encounter visit number: {visit_number}")
                    
                    elif resource_type == 'ServiceRequest':
                        placer_order = resource.get('identifier', [{}])[0].get('value', 'N/A') if resource.get('identifier') else 'N/A'
                        print(f"   ServiceRequest placer order: {placer_order}")
                
                # OPTIONAL: Validate bundle before sending (if server supports $validate)
                validation_result = HL7Pipeline._validate_bundle_if_supported(fhir_client, bundle, trace_id)
                if validation_result and not validation_result.get("valid", True):
                    log_to_db("bundle_validation_failed", f"Bundle validation failed: {validation_result}", trace_id)
                    return {
                        "trace_id": trace_id,
                        "status": "error",
                        "error_type": "BUNDLE_VALIDATION_ERROR",
                        "error_message": f"Bundle validation failed: {validation_result.get('issues', [])}",
                        "http_status": 400
                    }
                
                # Send bundle to FHIR server
                response = fhir_client.create_transaction_bundle(bundle)
                
                log_to_db("fhir_bundle_sent", f"Bundle sent to FHIR server, response status: {response.status_code}", trace_id)
                
                # Process response and extract resource IDs
                if response.status_code in [200, 201]:
                    response_data = response.json()
                    log_to_db("fhir_response_received", f"FHIR server response: {json.dumps(response_data)[:1000]}", trace_id)
                    
                    # Extract created/updated resource IDs from response
                    resource_ids = HL7Pipeline._extract_resource_ids_from_response(response_data, bundle, trace_id)
                    
                    # Count created vs updated resources
                    created_count = sum(1 for entry in response_data.get('entry', []) 
                                      if entry.get('response', {}).get('status', '').startswith('201'))
                    updated_count = sum(1 for entry in response_data.get('entry', []) 
                                      if entry.get('response', {}).get('status', '').startswith('200'))
                    
                    log_to_db("pipeline_completed", f"Pipeline completed successfully. Created: {created_count}, Updated: {updated_count}", trace_id)
                    
                    return {
                        "trace_id": trace_id,
                        "status": "success",
                        "fhir_resources": len(fhir_resources),
                        "resource_ids": resource_ids,
                        "created_count": created_count,
                        "updated_count": updated_count,
                        "bundle_entry_count": len(bundle['entry']),
                        "server_status": response.status_code,
                        "operation_outcome": response_data,
                        "http_status": 201
                    }
                else:
                    # Handle FHIR server errors
                    error_message = f"FHIR server error: {response.status_code}"
                    try:
                        error_data = response.json()
                        if 'issue' in error_data:
                            error_message += f" - {error_data['issue']}"
                    except:
                        error_message += f" - {response.text[:200]}"
                    
                    log_to_db("fhir_server_error", error_message, trace_id)
                    return {
                        "trace_id": trace_id,
                        "status": "error",
                        "error_type": "FHIR_SERVER_ERROR",
                        "error_message": error_message,
                        "http_status": response.status_code
                    }
                    
            except Exception as e:
                log_to_db("fhir_client_error", str(e), trace_id)
                return {
                    "trace_id": trace_id,
                    "status": "error",
                    "error_type": "FHIR_CLIENT_ERROR",
                    "error_message": str(e),
                    "http_status": 500
                }
                
        except Exception as e:
            log_to_db("mapping_error", str(e), trace_id)
            return {
                "trace_id": trace_id,
                "status": "error",
                "error_type": "MAPPING_ERROR",
                "error_message": str(e),
                "http_status": 500
            }

    @staticmethod
    def _validate_bundle_if_supported(fhir_client, bundle: Dict, trace_id: str) -> Optional[Dict]:
        """
        Validates the bundle using FHIR $validate operation if supported by the server.
        
        Args:
            fhir_client: FHIR client instance
            bundle: FHIR bundle to validate
            trace_id: Trace ID for logging
            
        Returns:
            Validation result dict or None if validation not supported
        """
        try:
            # Try to validate the bundle
            validation_response = fhir_client.validate_bundle(bundle)
            if validation_response:
                return validation_response
        except Exception as e:
            # Server doesn't support $validate or validation failed
            from app.logging import log_to_db
            log_to_db("validation_not_supported", f"Bundle validation not supported: {str(e)}", trace_id)
        
        return None

    @staticmethod
    def _extract_resource_ids_from_response(response_data: Dict, original_bundle: Dict, trace_id: str) -> Dict[str, str]:
        """
        Extracts actual resource IDs from FHIR server response and maps them to bundle entries.
        
        Args:
            response_data: Response from FHIR server
            original_bundle: Original bundle sent to server
            trace_id: Trace ID for logging
            
        Returns:
            Dict mapping bundle entry indices to actual resource IDs
        """
        resource_ids = {}
        
        try:
            response_entries = response_data.get('entry', [])
            original_entries = original_bundle.get('entry', [])
            
            for i, (orig_entry, resp_entry) in enumerate(zip(original_entries, response_entries)):
                if i < len(response_entries):
                    response = resp_entry.get('response', {})
                    status = response.get('status', '')
                    
                    if status.startswith('201'):  # Created
                        # Extract location from response headers or response body
                        location = response.get('location', '')
                        if location:
                            # Extract resource ID from location URL
                            resource_id = location.split('/')[-1]
                            resource_ids[f"entry_{i}"] = resource_id
                            
                    elif status.startswith('200'):  # Updated
                        # For updates, the resource ID should be in the original bundle
                        full_url = orig_entry.get('fullUrl', '')
                        if full_url and full_url.startswith('urn:uuid:'):
                            # This was a new resource, extract ID from response
                            location = response.get('location', '')
                            if location:
                                resource_id = location.split('/')[-1]
                                resource_ids[f"entry_{i}"] = resource_id
                        else:
                            # This was an existing resource, ID should be in fullUrl
                            resource_id = full_url.split('/')[-1]
                            resource_ids[f"entry_{i}"] = resource_id
                            
        except Exception as e:
            from app.logging import log_to_db
            log_to_db("resource_id_extraction_error", f"Error extracting resource IDs: {str(e)}", trace_id)
        
        return resource_ids

    @staticmethod
    def _create_fhir_compliant_bundle(fhir_resources: List[Dict], trace_id: str) -> Dict:
        """
        Erstellt einen FHIR-konformen Transaction Bundle mit lokalen Referenzen.
        
        Args:
            fhir_resources: Liste der FHIR-Ressourcen
            trace_id: Trace-ID für das Logging
            
        Returns:
            Dict: FHIR Transaction Bundle
        """
        from app.logging import log_to_db
        
        bundle = {
            "resourceType": "Bundle",
            "type": "transaction",
            "entry": []
        }
        
        # Track local identifiers for reference resolution
        local_identifiers = {}
        
        # First pass: Create entries and collect local IDs
        for i, resource in enumerate(fhir_resources):
            resource_type = resource.get("resourceType")
            if not resource_type:
                log_to_db("bundle_error", f"Resource {i} missing resourceType", trace_id)
                continue
            
            # Generate local identifier
            local_id = f"local-{resource_type.lower()}-{i}"
            local_identifiers[local_id] = {
                "resource_type": resource_type,
                "resource": resource,
                "index": i
            }
            
            # Create bundle entry
            entry = {
                "fullUrl": local_id,
                "resource": resource,
                "request": {
                    "method": "POST",
                    "url": resource_type
                }
            }
            
            # Add conditional create for duplicate detection
            conditional_criteria = HL7Pipeline._get_conditional_criteria(resource_type, resource)
            if conditional_criteria:
                entry["request"]["ifNoneExist"] = conditional_criteria
                log_to_db("duplicate_detection", f"Added conditional criteria for {resource_type}: {conditional_criteria}", trace_id)
            
            bundle["entry"].append(entry)
        
        # Second pass: Resolve references
        for entry in bundle["entry"]:
            resource = entry["resource"]
            HL7Pipeline._resolve_references_in_resource(resource, local_identifiers)
        
        log_to_db("bundle_created", f"Created bundle with {len(bundle['entry'])} entries", trace_id)
        return bundle

    @staticmethod
    def _resolve_local_references(resource: Dict, local_identifiers: Dict, trace_id: str):
        """
        Resolves local references within a resource using the local identifiers mapping.
        
        This method implements the FHIR specification for resolving local references:
        - Replaces placeholder references with proper local identifiers
        - Handles both absolute and relative local references
        - Follows FHIR reference resolution rules
        
        Args:
            resource: FHIR resource to process
            local_identifiers: Mapping of local identifiers to resource info
            trace_id: Trace ID for logging
        """
        from app.logging import log_to_db
        
        def resolve_references_recursive(obj, path=""):
            """Recursively resolve references in nested objects."""
            if isinstance(obj, dict):
                for key, value in obj.items():
                    current_path = f"{path}.{key}" if path else key
                    
                    if key == "reference" and isinstance(value, str):
                        # Handle different types of references
                        if value.startswith("urn:uuid:"):
                            # Already a valid local reference, no change needed
                            continue
                        elif value.startswith("urn:") and not value.startswith("urn:uuid:"):
                            # Custom local reference (e.g., urn:Patient_1) - preserve as is
                            # These will be resolved by the FHIR server during processing
                            continue
                        elif value.startswith("http"):
                            # External reference, no change needed
                            continue
                        elif value.startswith("/"):
                            # Absolute path reference, no change needed
                            continue
                        elif "placeholder-" in value:
                            # Legacy placeholder reference - resolve to local identifier
                            resolved_ref = HL7Pipeline._resolve_placeholder_reference(value, local_identifiers)
                            if resolved_ref:
                                obj[key] = resolved_ref
                                log_to_db("reference_resolved", f"Resolved {value} to {resolved_ref} at {current_path}", trace_id)
                            else:
                                log_to_db("reference_warning", f"Could not resolve placeholder reference: {value} at {current_path}", trace_id)
                        else:
                            # Relative reference - try to resolve using local identifiers
                            resolved_ref = HL7Pipeline._resolve_relative_reference(value, local_identifiers)
                            if resolved_ref:
                                obj[key] = resolved_ref
                                log_to_db("reference_resolved", f"Resolved relative reference {value} to {resolved_ref} at {current_path}", trace_id)
                            else:
                                log_to_db("reference_warning", f"Could not resolve relative reference: {value} at {current_path}", trace_id)
                    elif isinstance(value, (dict, list)):
                        resolve_references_recursive(value, current_path)
                        
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    current_path = f"{path}[{i}]" if path else f"[{i}]"
                    resolve_references_recursive(item, current_path)
        
        resolve_references_recursive(resource)

    @staticmethod
    def _resolve_placeholder_reference(placeholder: str, local_identifiers: Dict) -> Optional[str]:
        """
        Resolves legacy placeholder references to local identifiers.
        
        Args:
            placeholder: Placeholder string (e.g., "placeholder-patient")
            local_identifiers: Mapping of local identifiers to resource info
            
        Returns:
            Optional[str]: Local identifier if found, None otherwise
        """
        if placeholder == "placeholder-patient":
            # Find first Patient resource
            for local_id, info in local_identifiers.items():
                if info["resource_type"] == "Patient":
                    return local_id
        elif placeholder == "placeholder-encounter":
            # Find first Encounter resource
            for local_id, info in local_identifiers.items():
                if info["resource_type"] == "Encounter":
                    return local_id
        
        return None

    @staticmethod
    def _resolve_relative_reference(relative_ref: str, local_identifiers: Dict) -> Optional[str]:
        """
        Resolves relative references using local identifiers.
        
        This method implements the FHIR specification for relative local references:
        - Extracts resource type from relative reference
        - Finds matching resource in local identifiers
        - Returns appropriate local identifier
        
        Args:
            relative_ref: Relative reference (e.g., "Patient/123")
            local_identifiers: Mapping of local identifiers to resource info
            
        Returns:
            Optional[str]: Local identifier if found, None otherwise
        """
        # Parse relative reference format: "ResourceType/identifier"
        if "/" in relative_ref:
            resource_type, identifier = relative_ref.split("/", 1)
            
            # Find resource of the specified type
            for local_id, info in local_identifiers.items():
                if info["resource_type"] == resource_type:
                    # For now, return the first match of the resource type
                    # In a more sophisticated implementation, we could match by identifier
                    return local_id
        
        # If no "/" found, try to match by resource type only
        for local_id, info in local_identifiers.items():
            if info["resource_type"] == relative_ref:
                return local_id
        
        return None

    @staticmethod
    def _get_conditional_criteria(resource_type: str, resource: Dict) -> Optional[str]:
        """
        Generiert bedingte Suchkriterien für Duplikat-Erkennung.
        
        Args:
            resource_type: Typ der FHIR-Ressource
            resource: Ressourcen-Daten
            
        Returns:
            Optional[str]: Bedingte Suchkriterien oder None
        """
        if resource_type == 'Patient':
            # Primary: Check for existing patient by identifier
            if 'identifier' in resource and resource['identifier']:
                for identifier in resource['identifier']:
                    system = identifier.get('system', '')
                    value = identifier.get('value', '')
                    if system and value:
                        return f"identifier={system}|{value}"
            
            # Fallback: name + birth date + gender
            if 'name' in resource and resource['name'] and 'birthDate' in resource and 'gender' in resource:
                name = resource['name'][0]
                if name.get('family') and name.get('given') and resource.get('birthDate') and resource.get('gender'):
                    family = name['family']
                    given = name['given'][0] if isinstance(name['given'], list) else name['given']
                    birthdate = resource['birthDate']
                    gender = resource['gender']
                    return f"family={family}&given={given}&birthdate={birthdate}&gender={gender}"
                    
        elif resource_type == 'Encounter':
            # Check for existing encounter by identifier + patient reference
            if 'identifier' in resource and resource['identifier'] and 'subject' in resource:
                for identifier in resource['identifier']:
                    system = identifier.get('system', '')
                    value = identifier.get('value', '')
                    patient_ref = resource['subject'].get('reference', '')
                    if system and value and patient_ref:
                        return f"identifier={system}|{value}&subject={patient_ref}"
                        
        elif resource_type == 'ServiceRequest':
            # Check for existing service request by identifier + patient reference
            if 'identifier' in resource and resource['identifier'] and 'subject' in resource:
                for identifier in resource['identifier']:
                    system = identifier.get('system', '')
                    value = identifier.get('value', '')
                    patient_ref = resource['subject'].get('reference', '')
                    if system and value and patient_ref:
                        return f"identifier={system}|{value}&subject={patient_ref}"
                        
        elif resource_type == 'Condition':
            # Check for existing condition by diagnosis code + patient reference
            if 'code' in resource and 'coding' in resource['code'] and 'subject' in resource:
                for coding in resource['code']['coding']:
                    system = coding.get('system', '')
                    code = coding.get('code', '')
                    patient_ref = resource['subject'].get('reference', '')
                    if system and code and patient_ref:
                        return f"code={system}|{code}&subject={patient_ref}"
                        
        return None  # No conditional criteria available 