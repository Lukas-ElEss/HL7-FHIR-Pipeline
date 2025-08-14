import csv
import os
import uuid
import json
from datetime import datetime
from typing import Dict, List, Any, Optional
import hl7

from fhir.resources.R4B.messageheader import MessageHeader
from fhir.resources.R4B.patient import Patient
from fhir.resources.R4B.encounter import Encounter
from fhir.resources.R4B.servicerequest import ServiceRequest
from fhir.resources.R4B.practitioner import Practitioner
from fhir.resources.R4B.organization import Organization
from fhir.resources.R4B.humanname import HumanName
from fhir.resources.R4B.identifier import Identifier
from fhir.resources.R4B.address import Address
from fhir.resources.R4B.contactpoint import ContactPoint
from fhir.resources.R4B.coding import Coding
from fhir.resources.R4B.codeableconcept import CodeableConcept
from fhir.resources.R4B.reference import Reference
from fhir.resources.R4B.period import Period
from fhir.resources.R4B.timing import Timing
from fhir.resources.R4B.encounter import EncounterParticipant, EncounterDiagnosis
from fhir.resources.R4B.codeablereference import CodeableReference
from fhir.resources.R4B.condition import Condition

# Import the new transaction client
from client.fhir_client import BundleBuilder, FHIRTransactionClient, FHIRResponse

# Import individual handlers
from .handlers import (
    MSHToMessageHeaderHandler,
    PIDToPatientHandler,
    PV1ToEncounterHandler,
    ORCToServiceRequestHandler,
    TQ1ToServiceRequestHandler,
    OBRToServiceRequestHandler,
    DG1ToConditionHandler
)

MAPPING_BASE_PATH = os.path.join(os.path.dirname(__file__), 'mapping_tables/v2-to-fhir/mappings')

class MappingRegistry:
    """
    Registry für Mapping-Konfigurationen.
    """
    
    def __init__(self, mappings_path: str = MAPPING_BASE_PATH):
        """
        Initialisiert die Mapping-Registry.
        
        Args:
            mappings_path (str): Pfad zu den Mapping-CSV-Dateien
        """
        self.segment_mappings = {}
        self.datatype_mappings = {}  # Added for datatype mappings
        self.mappings_path = mappings_path
        self._load_mappings()
    
    def _load_mappings(self):
        """
        Lädt alle Mapping-Konfigurationen aus CSV-Dateien.
        """
        segments_path = os.path.join(self.mappings_path, 'segments')
        datatypes_path = os.path.join(self.mappings_path, 'datatypes')
        
        if not os.path.exists(segments_path):
            print(f"Warning: Segments mapping path not found: {segments_path}")
            return
        
        # Load segment mappings
        for filename in os.listdir(segments_path):
            if filename.endswith('.csv'):
                segment_name = filename.replace('.csv', '').upper()
                file_path = os.path.join(segments_path, filename)
                self.segment_mappings[segment_name] = self._load_csv_mapping(file_path)
                print(f"Loaded {len(self.segment_mappings[segment_name])} mappings for segment {segment_name}")
        
        # Load datatype mappings if directory exists
        if os.path.exists(datatypes_path):
            for filename in os.listdir(datatypes_path):
                if filename.endswith('.csv') and '[' in filename and ']' in filename:
                    # Extract datatype mapping identifier (e.g., "XCN[Practitioner]")
                    datatype_key = filename.replace('.csv', '')
                    file_path = os.path.join(datatypes_path, filename)
                    self.datatype_mappings[datatype_key] = self._load_datatype_mapping(file_path)
                    print(f"Loaded datatype mapping: {datatype_key}")
    
    def _load_csv_mapping(self, file_path: str) -> List[Dict]:
        """
        Lädt ein Mapping aus einer CSV-Datei.
        
        Args:
            file_path (str): Pfad zur CSV-Datei
            
        Returns:
            List[Dict]: Liste der Mapping-Einträge
        """
        mappings = []
        try:
            with open(file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    if row.get('identifier') and row.get('fhir_attribute'):
                        mappings.append(dict(row))
        except Exception as e:
            print(f"Error loading mapping from {file_path}: {e}")
        
        return mappings
    
    def _load_datatype_mapping(self, file_path: str) -> List[Dict]:
        """
        Lädt ein Datatype-Mapping aus einer CSV-Datei.
        
        Args:
            file_path (str): Pfad zur CSV-Datei
            
        Returns:
            List[Dict]: Liste der Datatype-Mapping-Einträge
        """
        mappings = []
        try:
            with open(file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    mappings.append(dict(row))
        except Exception as e:
            print(f"Error loading datatype mapping from {file_path}: {e}")
        
        return mappings
    
    def get_mappings_for_segment(self, segment_name: str, resource_type: str = None) -> List[Dict]:
        """
        Gibt die Mapping-Konfiguration für ein bestimmtes Segment zurück.
        
        Args:
            segment_name (str): Name des HL7-Segments
            resource_type (str, optional): FHIR-Ressourcentyp
            
        Returns:
            List[Dict]: Liste der Mapping-Einträge
        """
        mappings = self.segment_mappings.get(segment_name, [])
        if resource_type:
            mappings = [m for m in mappings if m.get('fhir_resource') == resource_type]
        return mappings
    
    def process_datatype_mapping(self, data_type_mapping: str, hl7_value, context: 'SimpleResourceContext') -> Optional[Dict]:
        """
        Processes a datatype mapping (e.g., XCN[Practitioner]) and creates the appropriate FHIR resource.
        
        Args:
            data_type_mapping (str): The datatype mapping identifier (e.g., "XCN[Practitioner]")
            hl7_value: The HL7 value to process
            context (SimpleResourceContext): The current resource context
            
        Returns:
            Optional[Dict]: The created FHIR resource or None
        """
        if data_type_mapping == 'XCN[Practitioner]':
            return self._create_practitioner_from_xcn(hl7_value, context)
        elif data_type_mapping == 'HD[Organization]':
            return self._create_organization_from_hd(hl7_value, context)
        else:
            print(f"   Warning: Unknown datatype mapping: {data_type_mapping}")
            return None
    
    def _create_practitioner_from_xcn(self, xcn_value, context: 'SimpleResourceContext') -> Optional[Dict]:
        """
        Creates a Practitioner resource from XCN datatype.
        
        Args:
            xcn_value: The XCN value from HL7
            context (SimpleResourceContext): The current resource context
            
        Returns:
            Optional[Dict]: The created Practitioner resource as dict
        """
        if not xcn_value or len(xcn_value) == 0:
            return None
        
        # Handle XCN format: ID^LastName^FirstName^...
        if len(xcn_value) > 0 and len(xcn_value[0]) > 0:
            practitioner_id = str(xcn_value[0][0]) if len(xcn_value[0]) > 0 else ''
            practitioner_family = str(xcn_value[0][1]) if len(xcn_value[0]) > 1 else ''
            practitioner_given = str(xcn_value[0][2]) if len(xcn_value[0]) > 2 else ''
            
            if practitioner_id or practitioner_family or practitioner_given:
                practitioner_dict = {
                    "resourceType": "Practitioner",
                    "id": context.get_temp_id('Practitioner'),
                    "identifier": [
                        {
                            "value": practitioner_id,
                            "system": "http://hospital.local/practitioner-id"
                        }
                    ] if practitioner_id else [],
                    "name": [
                        {
                            "family": practitioner_family,
                            "given": [practitioner_given] if practitioner_given else []
                        }
                    ] if (practitioner_family or practitioner_given) else []
                }
                
                # Create a simple object with .id attribute for compatibility
                class SimpleResource:
                    def __init__(self, resource_dict):
                        self.id = resource_dict['id']
                        self._dict = resource_dict
                    
                    def dict(self):
                        return self._dict
                
                resource_obj = SimpleResource(practitioner_dict)
                context.add_resource('Practitioner', resource_obj)
                print(f"   Created Practitioner: {practitioner_id} {practitioner_family}, {practitioner_given}")
                return resource_obj
        
        return None
    
    def _create_organization_from_hd(self, hd_value, context: 'SimpleResourceContext') -> Optional[Dict]:
        """
        Creates an Organization resource from HD datatype.
        
        Args:
            hd_value: The HD value from HL7
            context (SimpleResourceContext): The current resource context
            
        Returns:
            Optional[Dict]: The created Organization resource as dict
        """
        # HD format: NamespaceID^UniversalID^UniversalIDType
        if not hd_value or len(hd_value) == 0:
            return None
        
        if len(hd_value) > 0 and len(hd_value[0]) > 0:
            org_id = str(hd_value[0][0]) if len(hd_value[0]) > 0 else ''
            
            if org_id:
                organization_dict = {
                    "resourceType": "Organization",
                    "id": context.get_temp_id('Organization'),
                    "identifier": [
                        {
                            "value": org_id,
                            "system": "http://hospital.local/organization-id"
                        }
                    ],
                    "name": org_id
                }
                
                # Create a simple object with .id attribute for compatibility
                class SimpleResource:
                    def __init__(self, resource_dict):
                        self.id = resource_dict['id']
                        self._dict = resource_dict
                    
                    def dict(self):
                        return self._dict
                
                resource_obj = SimpleResource(organization_dict)
                context.add_resource('Organization', resource_obj)
                print(f"   Created Organization: {org_id}")
                return resource_obj
        
        return None

class SimpleResourceContext:
    """
    Einfacher Kontext für die Verwaltung von FHIR-Ressourcen während des Mappings.
    """
    
    def __init__(self):
        """
        Initialisiert den Ressourcen-Kontext.
        """
        self.resource_map = {}
        self.temp_id_counter = {}
    
    def get_temp_id(self, resource_type: str) -> str:
        """
        Generiert eine temporäre ID für eine Ressource.
        
        Args:
            resource_type (str): Typ der FHIR-Ressource
            
        Returns:
            str: Temporäre ID
        """
        if resource_type not in self.temp_id_counter:
            self.temp_id_counter[resource_type] = 0
        
        self.temp_id_counter[resource_type] += 1
        return f"temp-{resource_type.lower()}-{self.temp_id_counter[resource_type]}"
    
    def add_resource(self, resource_type: str, resource):
        """
        Fügt eine Ressource zum Kontext hinzu.
        
        Args:
            resource_type (str): Typ der FHIR-Ressource
            resource: Die FHIR-Ressource
        """
        if resource_type not in self.resource_map:
            self.resource_map[resource_type] = {}
        
        # Extrahiere ID aus der Ressource
        if hasattr(resource, 'id') and resource.id:
            temp_id = resource.id
        else:
            temp_id = resource.id
        
        self.resource_map[resource_type][temp_id] = resource

# All handler classes have been moved to individual files in the handlers/ directory:
# - MSHToMessageHeaderHandler -> handlers/msh_messageheader_handler.py
# - PIDToPatientHandler -> handlers/pid_patient_handler.py  
# - PV1ToEncounterHandler -> handlers/pv1_encounter_handler.py
# - ORCToServiceRequestHandler -> handlers/orc_servicerequest_handler.py
# - TQ1ToServiceRequestHandler -> handlers/tq1_servicerequest_handler.py
# - OBRToServiceRequestHandler -> handlers/obr_servicerequest_handler.py
# - DG1ToConditionHandler -> handlers/dg1_condition_handler.py

def process_message(hl7_message: hl7.Message, registry: MappingRegistry = None, trace_id: str = None) -> Dict:
    """
    Verarbeitet eine HL7-Nachricht und erstellt entsprechende FHIR-Ressourcen.
    
    Args:
        hl7_message (hl7.Message): Die zu verarbeitende HL7-Nachricht
        registry (MappingRegistry): Mapping-Registry
        trace_id (str, optional): Trace-ID für Logging
        
    Returns:
        Dict: Verarbeitungsergebnis mit FHIR-Ressourcen
    """
    if trace_id:
        print(f"Processing HL7 message with trace ID: {trace_id}")
    
    # Create registry if not provided
    if registry is None:
        registry = MappingRegistry()
    
    context = SimpleResourceContext()
    
    # Verarbeite alle Segmente der Nachricht
    for segment in hl7_message:
        segment_name = segment[0][0].strip()
        print(f"Processing segment: {segment_name}")
        
        # Finde den passenden Handler für dieses Segment
        handler = None
        for handler_class in [
            MSHToMessageHeaderHandler,
            PIDToPatientHandler,
            PV1ToEncounterHandler,
            ORCToServiceRequestHandler,
            TQ1ToServiceRequestHandler,
            OBRToServiceRequestHandler,
            DG1ToConditionHandler
        ]:
            if handler_class.can_handle(segment_name, context):
                handler = handler_class()
                break
        
        if handler:
            try:
                result = handler.handle(segment, context, registry)
                if result:
                    print(f"  Created {segment_name} -> {result.get('resourceType', 'Unknown')}")
            except Exception as e:
                print(f"  Error processing {segment_name}: {e}")
        else:
            print(f"  No handler found for segment: {segment_name}")
    
    # Erstelle Transaction Bundle mit neuer FHIR Client Implementation
    print("\n=== CREATING FHIR TRANSACTION BUNDLE ===")
    
    # Initialize new FHIR client
    fhir_server_url = "http://10.0.2.2:5555/fhir"
    client = FHIRTransactionClient(fhir_server_url)
    builder = BundleBuilder(fhir_server_url)
    
    # Sammle alle Ressourcen und erstelle temporäre IDs
    temp_id_mapping = {}
    resource_order = ["Patient", "MessageHeader", "Encounter", "ServiceRequest", "Condition"]
    
    # Add resources in order to ensure proper reference resolution
    for resource_type in resource_order:
        if resource_type in context.resource_map:
            for old_temp_id, resource in context.resource_map[resource_type].items():
                # Konvertiere FHIR-Resource zu JSON
                resource_json = json.loads(resource.json())
                print(f"   Adding {resource_type} to bundle: {old_temp_id}")
                
                # Debug: Show identifiers for key resources
                if resource_type == "Encounter" and "identifier" in resource_json:
                    print(f"     Encounter identifiers: {resource_json['identifier']}")
                elif resource_type == "Patient" and "identifier" in resource_json:
                    print(f"     Patient identifiers: {resource_json['identifier']}")
                elif resource_type == "ServiceRequest" and "identifier" in resource_json:
                    print(f"     ServiceRequest identifiers: {resource_json['identifier']}")
                
                # Add resource to bundle and get new temp ID
                new_temp_id = builder.add_resource(resource_json)
                temp_id_mapping[old_temp_id] = new_temp_id
                print(f"     Mapped {old_temp_id} → {new_temp_id}")
    
    # Clear the builder and re-add resources with corrected references
    print("   Setting up resource references...")
    builder = BundleBuilder(fhir_server_url)  # Create new builder
    final_temp_id_mapping = {}
    
    # First pass: Add all resources and collect their new temp IDs
    for resource_type in resource_order:
        if resource_type in context.resource_map:
            for old_temp_id, resource in context.resource_map[resource_type].items():
                resource_json = json.loads(resource.json())
                new_temp_id = builder.add_resource(resource_json)
                final_temp_id_mapping[old_temp_id] = new_temp_id
                print(f"     Resource {resource_type}: {old_temp_id} → {new_temp_id}")
    
    # Update placeholder references with actual urn:uuid references
    print("   Updating placeholder references...")
    def _update_placeholder_references(bundle_dict: Dict, final_temp_id_mapping: Dict) -> Dict:
        """
        Aktualisiert Placeholder-Referenzen in Bundle-Ressourcen.
        """
        def replace_reference(obj, path=""):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    current_path = f"{path}.{key}" if path else key
                    if key == "reference" and isinstance(value, str):
                        if value == "placeholder-patient":
                            # Find Patient resource in bundle
                            for entry in bundle_dict.get("entry", []):
                                if entry.get("resource", {}).get("resourceType") == "Patient":
                                    obj[key] = entry.get("fullUrl", "")
                                    print(f"     Replaced placeholder-patient with {obj[key]} at {current_path}")
                                    break
                        elif value == "placeholder-encounter":
                            # Find Encounter resource in bundle
                            for entry in bundle_dict.get("entry", []):
                                if entry.get("resource", {}).get("resourceType") == "Encounter":
                                    obj[key] = entry.get("fullUrl", "")
                                    print(f"     Replaced placeholder-encounter with {obj[key]} at {current_path}")
                                    break
                        elif value.startswith("Practitioner/") or value.startswith("Organization/"):
                            # These should stay as-is for now (server will handle)
                            pass
                    else:
                        replace_reference(value, current_path)
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    replace_reference(item, f"{path}[{i}]")
        
        replace_reference(bundle_dict)
        return bundle_dict
    
    # Get bundle dictionary and update references
    bundle_dict = builder.get_bundle()
    bundle_dict = _update_placeholder_references(bundle_dict, final_temp_id_mapping)
    
    print(f"   Final bundle has {len(bundle_dict.get('entry', []))} entries")
    
    # Sende Bundle an FHIR Server mit Duplikate-Behandlung
    print("   Sending transaction bundle to FHIR server...")
    try:
        response: FHIRResponse = client.send_transaction_with_duplicate_detection(bundle_dict)
        
        if response.is_success():
            print(f"✅ FHIR transaction successful!")
            print(f"   Status: {response.status_code}")
            print(f"   Bundle entries: {len(response.data.get('entry', []))}")
            
            # Extract resource IDs that were assigned by the server
            resource_ids = {}
            if response.response_info and response.response_info.temp_to_actual_mapping:
                for temp_id, actual_id in response.response_info.temp_to_actual_mapping.items():
                    # Determine resource type from temp_id
                    for resource_type in resource_order:
                        if temp_id in final_temp_id_mapping.values():
                            # Find the original resource type
                            for orig_temp_id, mapped_temp_id in final_temp_id_mapping.items():
                                if mapped_temp_id == temp_id:
                                    for rt, resources in context.resource_map.items():
                                        if orig_temp_id in resources:
                                            if rt not in resource_ids:
                                                resource_ids[rt] = []
                                            resource_ids[rt].append(actual_id)
                                            print(f"   {rt}: {temp_id} → {actual_id}")
                                            break
                                    break
                            break
            
            return {
                "status": "success",
                "message": "HL7 message successfully processed and sent to FHIR server",
                "fhir_response": response.data,
                "resource_ids": resource_ids,
                "fhir_resources": len(bundle_dict.get('entry', [])),
                "temp_to_actual_mapping": response.response_info.temp_to_actual_mapping if response.response_info else {}
            }
        else:
            print(f"❌ FHIR transaction failed!")
            print(f"   Status: {response.status_code}")
            print(f"   Error: {response.error_message}")
            return {
                "status": "error",
                "message": f"FHIR server error: {response.error_message}",
                "fhir_response": response.data,
                "resource_ids": {},
                "fhir_resources": 0
            }
    
    except Exception as e:
        print(f"❌ Exception during FHIR transaction: {e}")
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "message": f"Exception during FHIR processing: {str(e)}",
            "fhir_response": None,
            "resource_ids": {},
            "fhir_resources": 0
        }

def _update_placeholder_references(bundle_entries: List[Dict], context: SimpleResourceContext) -> List[Dict]:
    """
    Aktualisiert Placeholder-Referenzen in Bundle-Einträgen.
    
    Args:
        bundle_entries (List[Dict]): Liste der Bundle-Einträge
        context (SimpleResourceContext): Ressourcen-Kontext
        
    Returns:
        List[Dict]: Aktualisierte Bundle-Einträge
    """
    patient_temp_id = None
    encounter_temp_id = None
    
    # Finde Patient und Encounter Temp-IDs
    for entry in bundle_entries:
        resource = entry.get('resource', {})
        if resource.get('resourceType') == 'Patient':
            patient_temp_id = entry.get('fullUrl', '')
        elif resource.get('resourceType') == 'Encounter':
            encounter_temp_id = entry.get('fullUrl', '')
    
    # Aktualisiere Referenzen in allen Ressourcen
    for entry in bundle_entries:
        resource = entry.get('resource', {})
        _replace_references_in_resource(resource, patient_temp_id, encounter_temp_id)
    
    return bundle_entries

def _replace_references_in_resource(resource: Dict, patient_temp_id: str, encounter_temp_id: str):
    """
    Ersetzt Placeholder-Referenzen in einer Ressource.
    
    Args:
        resource (Dict): FHIR-Ressource
        patient_temp_id (str): Temporäre ID des Patienten
        encounter_temp_id (str): Temporäre ID des Encounters
    """
    def replace_in_dict(obj):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key == 'reference' and isinstance(value, str):
                    if value == 'placeholder-patient' and patient_temp_id:
                        obj[key] = patient_temp_id
                        print(f"    Replaced placeholder-patient with {patient_temp_id}")
                    elif value == 'placeholder-encounter' and encounter_temp_id:
                        obj[key] = encounter_temp_id
                        print(f"    Replaced placeholder-encounter with {encounter_temp_id}")
                else:
                    replace_in_dict(value)
        elif isinstance(obj, list):
            for item in obj:
                replace_in_dict(item)
    
    replace_in_dict(resource)
