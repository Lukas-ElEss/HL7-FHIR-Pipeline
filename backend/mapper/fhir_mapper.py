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

# FHIR client imports removed - now handled by pipeline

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
                # Extract segment name from filename like "HL7 Segment - FHIR R4_ PID[Patient] - PID.csv"
                # We want just "PID"
                segment_name = self._extract_segment_name_from_filename(filename)
                if segment_name:
                    file_path = os.path.join(segments_path, filename)
                    self.segment_mappings[segment_name] = self._load_csv_mapping(file_path)
                    print(f"Loaded {len(self.segment_mappings[segment_name])} mappings for segment {segment_name} from {filename}")
                else:
                    print(f"Warning: Could not extract segment name from filename: {filename}")
        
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
                # Handle multi-row headers by finding the row with proper column names
                lines = csvfile.readlines()
                header_row_index = 0
                
                # Look for the row that contains 'Identifier' and 'FHIR Attribute'
                for i, line in enumerate(lines):
                    if 'Identifier' in line and 'FHIR Attribute' in line:
                        header_row_index = i
                        break
                
                # Reset file pointer and skip to the header row
                csvfile.seek(0)
                for i in range(header_row_index):
                    next(csvfile)
                
                reader = csv.DictReader(csvfile)
                for row in reader:
                    # Handle different column name formats
                    identifier = row.get('identifier') or row.get('Identifier')
                    fhir_attribute = row.get('fhir_attribute') or row.get('FHIR Attribute')
                    
                    if identifier and fhir_attribute:
                        # Normalize the column names for consistency
                        normalized_row = dict(row)
                        normalized_row['identifier'] = identifier
                        normalized_row['fhir_attribute'] = fhir_attribute
                        mappings.append(normalized_row)
        except Exception as e:
            print(f"Error loading mapping from {file_path}: {e}")
        
        return mappings
    
    def _extract_segment_name_from_filename(self, filename: str) -> str:
        """
        Extracts the segment name from filenames like:
        "HL7 Segment - FHIR R4_ PID[Patient] - PID.csv" -> "PID"
        "HL7 Segment - FHIR R4_ MSH[MessageHeader] - R4.csv" -> "MSH"
        """
        import re
        
        # Remove .csv extension
        name = filename.replace('.csv', '')
        
        # Pattern to extract segment name: Look for pattern "_ SEGMENT[...]"
        pattern = r'HL7 Segment - FHIR R4_ ([A-Z0-9]+)\['
        match = re.search(pattern, name)
        if match:
            return match.group(1)
        
        # Fallback: Look for segment pattern at end: "- SEGMENT.csv" or "- SEGMENT"
        pattern2 = r'- ([A-Z0-9]+)$'
        match2 = re.search(pattern2, name)
        if match2:
            return match2.group(1)
        
        return None
    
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
        
        # Extrahiere ID aus der Ressource oder generiere eine neue
        if hasattr(resource, 'id') and resource.id:
            temp_id = resource.id
        else:
            import uuid
            temp_id = f"urn:uuid:{uuid.uuid4()}"
        
        self.resource_map[resource_type][temp_id] = resource

# All handler classes have been moved to individual files in the handlers/ directory:
# - MSHToMessageHeaderHandler -> handlers/msh_messageheader_handler.py
# - PIDToPatientHandler -> handlers/pid_patient_handler.py  
# - PV1ToEncounterHandler -> handlers/pv1_encounter_handler.py
# - ORCToServiceRequestHandler -> handlers/orc_servicerequest_handler.py
# - TQ1ToServiceRequestHandler -> handlers/tq1_servicerequest_handler.py
# - OBRToServiceRequestHandler -> handlers/obr_servicerequest_handler.py
# - DG1ToConditionHandler -> handlers/dg1_condition_handler.py

def process_message(hl7_message, registry, trace_id):
    """
    Verarbeitet HL7-Nachrichten und konvertiert sie in FHIR-Ressourcen.
    
    Args:
        hl7_message: Parsed HL7 message
        registry: Mapping registry
        trace_id: Trace ID for logging
        
    Returns:
        dict: Mapping result with FHIR resources
    """
    print("=== HL7 TO FHIR MAPPING PROCESS ===")
    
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
                print(f"  Using handler: {handler_class.__name__}")
                break
        
        if handler:
            try:
                result = handler.handle(segment, context, registry)
                if result:
                    # Handle both FHIR objects and dictionaries
                    if hasattr(result, 'resourceType'):
                        resource_type = result.resourceType
                    elif isinstance(result, dict):
                        resource_type = result.get('resourceType', 'Unknown')
                    else:
                        resource_type = 'Unknown'
                    print(f"  Created {segment_name} -> {resource_type}")
            except Exception as e:
                print(f"  Error processing {segment_name}: {e}")
        else:
            print(f"  No handler found for segment: {segment_name}")
    
    # Collect all FHIR resources from context
    print("\n=== COLLECTING FHIR RESOURCES ===")
    
    all_resources = []
    resource_order = ["Patient", "MessageHeader", "Encounter", "ServiceRequest", "Condition"]
    
    for resource_type in resource_order:
        if resource_type in context.resource_map:
            for temp_id, resource in context.resource_map[resource_type].items():
                # Convert FHIR resource to JSON
                if hasattr(resource, 'json'):
                    resource_json = json.loads(resource.json())
                else:
                    resource_json = resource
                
                print(f"   Collected {resource_type}: {temp_id}")
                
                # Debug: Show identifiers for key resources
                if resource_type == "Encounter" and "identifier" in resource_json:
                    print(f"     Encounter identifiers: {resource_json['identifier']}")
                elif resource_type == "Patient" and "identifier" in resource_json:
                    print(f"     Patient identifiers: {resource_json['identifier']}")
                elif resource_type == "ServiceRequest" and "identifier" in resource_json:
                    print(f"     ServiceRequest identifiers: {resource_json['identifier']}")
                
                all_resources.append(resource_json)
    
    print(f"   Total resources collected: {len(all_resources)}")
    
    # Return mapping result with FHIR resources (no server communication)
    return {
        "status": "success",
        "message": "HL7 message successfully mapped to FHIR resources",
        "fhir_resources": all_resources,
        "resource_count": len(all_resources),
        "resource_types": list(set(resource.get('resourceType', 'Unknown') for resource in all_resources))
    }

def _update_placeholder_references(bundle_entries: List[Dict], context: SimpleResourceContext) -> List[Dict]:
    """
    This method is deprecated and replaced by the new FHIR-compliant local reference system.
    
    The new system handles local references properly in the pipeline layer according to
    the FHIR specification for local references within request bundles.
    
    Args:
        bundle_entries (List[Dict]): List of bundle entries
        context (SimpleResourceContext): Resource context
        
    Returns:
        List[Dict]: Unchanged bundle entries (no processing needed)
    """
    # This method is kept for backward compatibility but no longer processes references
    # Local references are now handled by the pipeline layer using proper FHIR-compliant methods
    print("   Note: Placeholder references are now handled by the FHIR-compliant pipeline")
    return bundle_entries

def _replace_references_in_resource(resource: Dict, patient_temp_id: str, encounter_temp_id: str):
    """
    This method is deprecated and replaced by the new FHIR-compliant local reference system.
    
    Args:
        resource (Dict): FHIR resource
        patient_temp_id (str): Patient temporary ID
        encounter_temp_id (str): Encounter temporary ID
    """
    # This method is kept for backward compatibility but no longer processes references
    # Local references are now handled by the pipeline layer using proper FHIR-compliant methods
    print("   Note: Reference replacement is now handled by the FHIR-compliant pipeline")
