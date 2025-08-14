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
    Dynamisches Mapping-Registry, das CSV-Mapping-Dateien lädt.
    """
    
    def __init__(self, mappings_path: str = MAPPING_BASE_PATH):
        """
        Initialisiert das Mapping-Registry.
        
        Args:
            mappings_path (str): Pfad zu den Mapping-Dateien
        """
        self.mappings_path = mappings_path
        self.segment_mappings = {}
        self.datatype_mappings = {}
        self._load_mappings()
    
    def _load_mappings(self):
        """
        Lädt alle Segment- und DataType-Mapping-CSVs.
        """
        # Load segment mappings
        segments_dir = os.path.join(self.mappings_path, 'segments')
        if not os.path.exists(segments_dir):
            raise FileNotFoundError(f"Segments directory not found: {segments_dir}")
        
        print(f"   Loading segment mappings from: {segments_dir}")
        for filename in os.listdir(segments_dir):
            if filename.endswith('.csv') and 'HL7 Segment - FHIR R4_' in filename:
                print(f"   Loading mapping file: {filename}")
                self._load_segment_mapping(filename)
        
        # Load datatype mappings
        datatypes_dir = os.path.join(self.mappings_path, 'datatypes')
        if os.path.exists(datatypes_dir):
            print(f"   Loading datatype mappings from: {datatypes_dir}")
            for filename in os.listdir(datatypes_dir):
                if filename.endswith('.csv') and 'HL7 Data Type - FHIR R4_' in filename:
                    print(f"   Loading datatype mapping file: {filename}")
                    self._load_datatype_mapping(filename)
        else:
            print(f"   Warning: Datatypes directory not found: {datatypes_dir}")
    
    def _load_segment_mapping(self, filename: str):
        """
        Lädt eine einzelne Segment-Mapping-CSV.
        
        Args:
            filename (str): Name der CSV-Datei
        """
        filepath = os.path.join(self.mappings_path, 'segments', filename)
        
        parts = filename.replace('HL7 Segment - FHIR R4_ ', '').replace('.csv', '').split('[')
        if len(parts) != 2:
            return
        
        segment = parts[0]
        resource = parts[1].split(']')[0]
        
        mappings = []
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            rows = list(reader)
            
            for row in rows[2:]:
                if len(row) >= 10 and row[0] and row[1]:
                    try:
                        mappings.append({
                            'sort_order': int(row[0]),
                            'identifier': row[1],
                            'hl7_field': row[2],
                            'data_type': row[3],
                            'fhir_attribute': row[9] if len(row) > 9 else '',
                            'fhir_data_type': row[11] if len(row) > 11 else '',
                            'condition': row[6] if len(row) > 6 else '',
                            'data_type_mapping': row[14] if len(row) > 14 else '',
                            'vocabulary_mapping': row[15] if len(row) > 15 else '',
                            'assignment': row[16] if len(row) > 16 else '',
                            'comments': row[18] if len(row) > 18 else ''
                        })
                    except (ValueError, IndexError):
                        continue
        
        key = f"{segment}[{resource}]"
        self.segment_mappings[key] = sorted(mappings, key=lambda x: x['sort_order'])
    
    def _load_datatype_mapping(self, filename: str):
        """
        Lädt eine einzelne DataType-Mapping-CSV.
        
        Args:
            filename (str): Name der CSV-Datei
        """
        filepath = os.path.join(self.mappings_path, 'datatypes', filename)
        
        # Parse filename: "HL7 Data Type - FHIR R4_ XCN[Practitioner] - Sheet1.csv"
        parts = filename.replace('HL7 Data Type - FHIR R4_ ', '').replace('.csv', '').split('[')
        if len(parts) != 2:
            return
        
        datatype = parts[0]  # "XCN"
        resource = parts[1].split(']')[0]  # "Practitioner"
        
        mappings = []
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            rows = list(reader)
            
            for row in rows[3:]:  # DataType CSVs start from row 4 (index 3)
                if len(row) >= 10 and row[0] and row[1]:
                    try:
                        mappings.append({
                            'sort_order': int(row[0]),
                            'identifier': row[1],
                            'hl7_field': row[2],
                            'data_type': row[3],
                            'fhir_attribute': row[9] if len(row) > 9 else '',
                            'fhir_data_type': row[11] if len(row) > 11 else '',
                            'condition': row[6] if len(row) > 6 else '',
                            'data_type_mapping': row[14] if len(row) > 14 else '',
                            'vocabulary_mapping': row[15] if len(row) > 15 else '',
                            'assignment': row[16] if len(row) > 16 else '',
                            'comments': row[18] if len(row) > 18 else ''
                        })
                    except (ValueError, IndexError):
                        continue
        
        key = f"{datatype}[{resource}]"
        self.datatype_mappings[key] = sorted(mappings, key=lambda x: x['sort_order'])
    
    def get_mappings_for_segment(self, segment_name: str, target_resource: str) -> List[Dict]:
        """
        Ruft Mappings für eine spezifische Segment-Ressource-Kombination ab.
        
        Args:
            segment_name (str): Name des HL7-Segments
            target_resource (str): Ziel-FHIR-Ressource
            
        Returns:
            List[Dict]: Liste der Mappings
        """
        key = f"{segment_name}[{target_resource}]"
        return self.segment_mappings.get(key, [])
    
    def get_mappings_for_datatype(self, datatype_name: str, target_resource: str) -> List[Dict]:
        """
        Ruft Mappings für eine spezifische DataType-Ressource-Kombination ab.
        
        Args:
            datatype_name (str): Name des HL7-DataType (z.B. "XCN")
            target_resource (str): Ziel-FHIR-Ressource (z.B. "Practitioner")
            
        Returns:
            List[Dict]: Liste der DataType-Mappings
        """
        key = f"{datatype_name}[{target_resource}]"
        return self.datatype_mappings.get(key, [])
    
    def process_datatype_mapping(self, data_type_mapping: str, hl7_value, context: 'SimpleResourceContext') -> Optional[Dict]:
        """
        Verarbeitet einen HL7-Datentyp basierend auf dem DataType-Mapping.
        
        Args:
            data_type_mapping (str): DataType-Mapping (z.B. "XCN[Practitioner]")
            hl7_value: Der HL7-Wert aus dem Segment
            context: Der Mapping-Kontext
            
        Returns:
            Optional[Dict]: Erstellte FHIR-Ressource oder None
        """
        if not data_type_mapping or '[' not in data_type_mapping:
            return None
        
        # Parse data_type_mapping: "XCN[Practitioner]" -> "XCN", "Practitioner"
        parts = data_type_mapping.split('[')
        if len(parts) != 2:
            return None
        
        datatype = parts[0]  # "XCN"
        resource_type = parts[1].rstrip(']')  # "Practitioner"
        
        print(f"   Processing datatype mapping: {data_type_mapping}")
        
        if datatype == "XCN" and resource_type == "Practitioner":
            return self._create_practitioner_from_xcn(hl7_value, context)
        elif datatype == "HD" and resource_type == "Organization":
            return self._create_organization_from_hd(hl7_value, context)
        else:
            print(f"   Unsupported datatype mapping: {data_type_mapping}")
            return None
    
    def _create_practitioner_from_xcn(self, xcn_value, context: 'SimpleResourceContext') -> Optional[Dict]:
        """
        Erstellt einen Practitioner aus einem XCN-Datentyp.
        
        Args:
            xcn_value: XCN-Wert aus dem HL7-Segment
            context: Mapping-Kontext
            
        Returns:
            Optional[Dict]: Erstellter Practitioner oder None
        """
        if not xcn_value or not str(xcn_value).strip():
            return None
        
        # Load XCN[Practitioner] mapping
        mappings = self.get_mappings_for_datatype('XCN', 'Practitioner')
        if not mappings:
            print(f"   Warning: No XCN[Practitioner] mappings found")
            return None
        
        practitioner = Practitioner(
            identifier=[],
            name=[],
            active=True
        )
        
        # Parse XCN components: ID^FamilyName^GivenName^...
        xcn_components = str(xcn_value).split('^') if xcn_value else []
        
        print(f"   Creating Practitioner from XCN: {xcn_components}")
        
        for mapping in mappings:
            field_id = mapping['identifier']
            fhir_attr = mapping['fhir_attribute']
            
            # XCN.1 - Person Identifier
            if field_id == 'XCN.1' and len(xcn_components) > 0 and xcn_components[0]:
                identifier = Identifier(
                    value=xcn_components[0],
                    system="http://hospital.local/practitioner-id"
                )
                practitioner.identifier.append(identifier)
                print(f"   Set practitioner identifier: {xcn_components[0]}")
            
            # XCN.2 - Family Name  
            elif field_id == 'XCN.2' and len(xcn_components) > 1 and xcn_components[1]:
                if not practitioner.name:
                    practitioner.name = [HumanName()]
                practitioner.name[0].family = xcn_components[1]
                print(f"   Set practitioner family name: {xcn_components[1]}")
            
            # XCN.3 - Given Name
            elif field_id == 'XCN.3' and len(xcn_components) > 2 and xcn_components[2]:
                if not practitioner.name:
                    practitioner.name = [HumanName()]
                if not practitioner.name[0].given:
                    practitioner.name[0].given = []
                practitioner.name[0].given.append(xcn_components[2])
                print(f"   Set practitioner given name: {xcn_components[2]}")
        
        # Generate temp ID and add to context
        temp_id = str(uuid.uuid4())
        practitioner.id = temp_id
        context.add_resource('Practitioner', practitioner)
        
        print(f"   Created Practitioner with ID: {temp_id}")
        return practitioner
    
    def _create_organization_from_hd(self, hd_value, context: 'SimpleResourceContext') -> Optional[Dict]:
        """
        Erstellt eine Organization aus einem HD-Datentyp.
        
        Args:
            hd_value: HD-Wert aus dem HL7-Segment
            context: Mapping-Kontext
            
        Returns:
            Optional[Dict]: Erstellte Organization oder None
        """
        # TODO: Implement HD[Organization] processing
        print(f"   HD[Organization] processing not yet implemented for: {hd_value}")
        return None

class SimpleResourceContext:
    """
    Simplified context for FHIR resource creation without reference management.
    """
    
    def __init__(self):
        """
        Initialize the resource context.
        """
        self.resource_map = {}
        self.temp_id_counter = 0
    
    def get_temp_id(self, resource_type: str) -> str:
        """
        Generate a temporary ID for a resource.
        
        Args:
            resource_type (str): Type of resource
            
        Returns:
            str: Temporary ID
        """
        self.temp_id_counter += 1
        temp_id = f"temp-{resource_type.lower()}-{self.temp_id_counter}"
        return temp_id
    
    def add_resource(self, resource_type: str, resource):
        """
        Add a resource to the context.
        
        Args:
            resource_type (str): Type of resource
            resource: FHIR resource
        """
        if resource_type not in self.resource_map:
            self.resource_map[resource_type] = {}
        
        if not hasattr(resource, 'id') or not resource.id:
            temp_id = self.get_temp_id(resource_type)
            resource.id = temp_id
        else:
            temp_id = resource.id
        
        self.resource_map[resource_type][temp_id] = resource

# Handler classes moved to individual files in handlers/ directory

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
                    if not message_header.destination:
                        from fhir.resources.R4B.messageheader import MessageHeaderDestination
                        message_header.destination = [MessageHeaderDestination(name="FHIR Mapper", endpoint=segment[6][0])]
                    else:
                        message_header.destination[0].endpoint = segment[6][0]
        
        context.add_resource('MessageHeader', message_header)
        return message_header
    
    def _format_datetime(self, dt_str: str) -> str:
        """
        Formatiert ein HL7-Datum/Zeit zu einem FHIR-Datum/Zeit.
        
        Args:
            dt_str (str): HL7-Datum/Zeit-String
            
        Returns:
            str: Formatierter FHIR-Datum/Zeit-String
        """
        if not dt_str:
            return None
        
        if len(dt_str) == 14:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:{dt_str[12:14]}"
        elif len(dt_str) == 12:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:00"
        elif len(dt_str) == 8:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}"
        
        return dt_str

class PIDToPatientHandler(BaseSegmentHandler):
    """
    Handler für PID → Patient-Mapping.
    """
    
    @classmethod
    def can_handle(cls, segment_name: str, context: SimpleResourceContext) -> bool:
        """
        Prüft, ob der Handler für PID-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context (MappingContext): Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'PID'
    
    def handle(self, segment: hl7.Segment, context: SimpleResourceContext, registry: MappingRegistry) -> Optional[Dict]:
        """
        Verarbeitet das PID-Segment und erstellt ein Patient-Objekt.
        
        Args:
            segment (hl7.Segment): Das PID-Segment
            context (MappingContext): Aktueller Mapping-Kontext
            registry (MappingRegistry): Mapping-Registry
            
        Returns:
            Optional[Dict]: Erstelltes Patient-Objekt
        """
        mappings = registry.get_mappings_for_segment('PID', 'Patient')
        
        patient = Patient(identifier=[], name=[], gender="unknown")
        
        for mapping in mappings:
            if not mapping['fhir_attribute']:
                continue
            
            field_id = mapping['identifier']
            fhir_attr = mapping['fhir_attribute']
            
            if field_id == 'PID-3':
                if len(segment) > 3 and len(segment[3]) > 0 and len(segment[3][0]) > 0:
                    identifier_value = str(segment[3][0][0]) if len(segment[3][0]) > 0 else ''
                    if identifier_value:
                        identifier = Identifier(system='HOSPITAL', value=identifier_value)
                        patient.identifier.append(identifier)
            
            elif field_id == 'PID-5':
                if len(segment) > 5 and len(segment[5]) > 0:
                    family_name = str(segment[5][0][0]) if len(segment[5][0]) > 0 else ''
                    given_name = str(segment[5][0][1]) if len(segment[5][0]) > 1 else ''
                    
                    if family_name or given_name:
                        name = HumanName(family=family_name, given=[given_name] if given_name else [])
                        patient.name.append(name)
            
            elif field_id == 'PID-7':
                if len(segment) > 7 and len(segment[7]) > 0 and len(segment[7][0]) > 0:
                    birth_date = str(segment[7][0]) if len(segment[7][0]) > 0 else ''
                    if birth_date:
                        formatted_date = self._format_date(birth_date)
                        if formatted_date:
                            patient.birthDate = formatted_date
            
            elif field_id == 'PID-8':
                if len(segment) > 8 and len(segment[8]) > 0 and len(segment[8][0]) > 0:
                    gender_code = str(segment[8][0][0]) if len(segment[8][0]) > 0 else ''
                    if gender_code:
                        gender_map = {'M': 'male', 'F': 'female', 'D': 'other', 'U': 'unknown'}
                        patient.gender = gender_map.get(gender_code.upper(), 'unknown')
            
            elif field_id == 'PID-11':
                if len(segment) > 11 and len(segment[11]) > 0:
                    address = self._parse_address(segment[11][0])
                    if address:
                        patient.address = [address]
            
            elif field_id == 'PID-13':
                if len(segment) > 13 and len(segment[13]) > 0 and len(segment[13][0]) > 0:
                    phone = str(segment[13][0]) if len(segment[13][0]) > 0 else ''
                    if phone:
                        telecom = ContactPoint(system='phone', value=phone, use='home')
                        patient.telecom = [telecom]
        
        context.add_resource('Patient', patient)
        return patient
    
    def _format_date(self, date_str: str) -> str:
        """
        Formatiert ein HL7-Datum zu einem FHIR-Datum.
        
        Args:
            date_str (str): HL7-Datum-String
            
        Returns:
            str: Formatierter FHIR-Datum-String
        """
        if not date_str:
            return None
        
        if date_str == '1':
            return None
        
        if len(date_str) == 8:
            return f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
        
        return date_str
    
    def _parse_address(self, address_components):
        """
        Parsiert HL7-Adresskomponenten zu einem FHIR-Adressobjekt.
        
        Args:
            address_components (list): Liste der HL7-Adresskomponenten
            
        Returns:
            Address: FHIR-Adressobjekt oder None
        """
        if not address_components or len(address_components) < 1:
            return None
        
        line = None
        city = None
        state = None
        postal_code = None
        country = None
        
        if len(address_components) > 0 and address_components[0]:
            line = [str(address_components[0])]
        
        if len(address_components) > 2 and address_components[2]:
            city = str(address_components[2])
        
        if len(address_components) > 3 and address_components[3]:
            state = str(address_components[3])
        
        if len(address_components) > 4 and address_components[4]:
            postal_code = str(address_components[4])
        
        if len(address_components) > 5 and address_components[5]:
            country = str(address_components[5])
        
        address_kwargs = {}
        if line:
            address_kwargs['line'] = line
        if city:
            address_kwargs['city'] = city
        if state:
            address_kwargs['state'] = state
        if postal_code:
            address_kwargs['postalCode'] = postal_code
        if country:
            address_kwargs['country'] = country
        
        if address_kwargs:
            return Address(**address_kwargs)
        
        return None

class PV1ToEncounterHandler(BaseSegmentHandler):
    """
    Handler für PV1 → Encounter-Mapping.
    """
    
    @classmethod
    def can_handle(cls, segment_name: str, context: SimpleResourceContext) -> bool:
        """
        Prüft, ob der Handler für PV1-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context (MappingContext): Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'PV1'
    
    def handle(self, segment: hl7.Segment, context: SimpleResourceContext, registry: MappingRegistry) -> Optional[Dict]:
        """
        Verarbeitet das PV1-Segment und erstellt ein Encounter-Objekt.
        
        Args:
            segment (hl7.Segment): Das PV1-Segment
            context (MappingContext): Aktueller Mapping-Kontext
            registry (MappingRegistry): Mapping-Registry
            
        Returns:
            Optional[Dict]: Erstelltes Encounter-Objekt
        """
        print(f"   PV1ToEncounterHandler.handle() called")
        mappings = registry.get_mappings_for_segment('PV1', 'Encounter')
        print(f"   PV1 mappings loaded: {len(mappings)} mappings")
        
        class_coding = Coding(system="http://terminology.hl7.org/CodeSystem/v3-ActCode", code="IMP", display="Inpatient Encounter")
        
        encounter = Encounter(
            status="in-progress",
            class_fhir=class_coding,
            participant=[],
            diagnosis=[]
        )
        
        if len(segment) > 19 and len(segment[19]) > 0 and len(segment[19][0]) > 0:
            visit_number = str(segment[19][0][0]) if len(segment[19][0]) > 0 else ''
            if visit_number:
                print(f"   Setting visit number identifier: {visit_number}")
                type_coding = Coding(system="http://terminology.hl7.org/CodeSystem/v2-0203", code="VN", display="visit number")
                type_concept = CodeableConcept(coding=[type_coding])
                identifier = Identifier(type=type_concept, value=visit_number)
                encounter.identifier = [identifier]
                print(f"   Encounter identifier set: {encounter.identifier}")
        
        for mapping in mappings:
            if not mapping['fhir_attribute']:
                continue
            
            field_id = mapping['identifier']
            fhir_attr = mapping['fhir_attribute']
            data_type_mapping = mapping.get('data_type_mapping', '')
            print(f"   Processing CSV mapping: {field_id} -> {fhir_attr}")
            
            if fhir_attr == 'class' and field_id == 'PV1-2':
                if len(segment) > 2 and segment[2][0]:
                    class_map = {'I': 'IMP', 'O': 'AMB', 'E': 'EMER'}
                    encounter.class_fhir.code = class_map.get(segment[2][0], 'IMP')
            
            # PV1-8: Attending Doctor (XCN datatype) - Use CSV-driven processing
            elif field_id == 'PV1-8':
                if len(segment) > 8 and segment[8]:
                    if data_type_mapping == 'XCN[Practitioner]':
                        # Use CSV-driven datatype processing
                        print(f"   Processing PV1-8 using {data_type_mapping}")
                        practitioner = registry.process_datatype_mapping(
                            data_type_mapping, 
                            segment[8], 
                            context
                        )
                        
                        if practitioner:
                            # Create participant with proper Practitioner reference
                            type_coding = Coding(
                                system="http://terminology.hl7.org/CodeSystem/v3-ParticipationType", 
                                code="ATND", 
                                display="attender"
                            )
                            type_concept = CodeableConcept(coding=[type_coding])
                            participant = EncounterParticipant(
                                type=[type_concept],
                                individual=Reference(reference=f"urn:uuid:{practitioner.id}")
                            )
                            encounter.participant.append(participant)
                            print(f"   Added participant with Practitioner/{practitioner.id}")
                    else:
                        # Fallback to old logic if no CSV mapping found (but warn)
                        print(f"   Warning: No XCN[Practitioner] mapping found for PV1-8, using fallback")
                        if len(segment[8]) > 0 and len(segment[8][0]) > 0:
                            surgeon_id = str(segment[8][0][0]) if len(segment[8][0]) > 0 else ''
                            surgeon_name = str(segment[8][0][1]) if len(segment[8][0]) > 1 else ''
                            
                            if surgeon_id or surgeon_name:
                                type_coding = Coding(
                                    system="http://terminology.hl7.org/CodeSystem/v3-ParticipationType", 
                                    code="ATND", 
                                    display="attender"
                                )
                                type_concept = CodeableConcept(coding=[type_coding])
                                individual_ref = Reference(
                                    reference=f"Practitioner/{surgeon_id}" if surgeon_id else None, 
                                    display=surgeon_name if surgeon_name else None
                                )
                                participant = EncounterParticipant(
                                    type=[type_concept],
                                    individual=individual_ref
                                )
                                encounter.participant.append(participant)
                                print(f"   Added fallback participant: Practitioner/{surgeon_id}")
            
            # PV1-44: Admit Date/Time
            elif field_id == 'PV1-44':
                if len(segment) > 44 and segment[44][0]:
                    admit_datetime = self._format_datetime(segment[44][0])
                    if admit_datetime:
                        encounter.period = Period(start=admit_datetime)
            
            elif field_id == 'PV1-45':
                if len(segment) > 45 and segment[45][0]:
                    discharge_datetime = self._format_datetime(segment[45][0])
                    if discharge_datetime:
                        if not encounter.period:
                            encounter.period = Period()
                        encounter.period.end = discharge_datetime
                        encounter.status = 'finished'
        
        # Add placeholder patient reference to link Encounter with Patient
        placeholder_patient_ref = Reference(reference="placeholder-patient")
        encounter.subject = placeholder_patient_ref
        
        print(f"   Adding Encounter to context with identifier: {encounter.identifier if hasattr(encounter, 'identifier') else 'None'}")
        context.add_resource('Encounter', encounter)
        return encounter
    
    def _format_datetime(self, dt_str: str) -> str:
        """
        Formatiert ein HL7-Datum/Zeit zu einem FHIR-Datum/Zeit.
        
        Args:
            dt_str (str): HL7-Datum/Zeit-String
            
        Returns:
            str: Formatierter FHIR-Datum/Zeit-String
        """
        if not dt_str:
            return None
        
        if len(dt_str) == 14:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:{dt_str[12:14]}"
        elif len(dt_str) == 12:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:00"
        elif len(dt_str) == 8:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}"
        
        return dt_str

class TQ1ToServiceRequestHandler(BaseSegmentHandler):
    """
    Handler für TQ1 → ServiceRequest-Mapping (Zeitplanungsinfo).
    """
    
    @classmethod
    def can_handle(cls, segment_name: str, context: SimpleResourceContext) -> bool:
        """
        Prüft, ob der Handler für TQ1-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context (MappingContext): Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'TQ1'
    
    def handle(self, segment: hl7.Segment, context: SimpleResourceContext, registry: MappingRegistry) -> Optional[Dict]:
        """
        Verarbeitet das TQ1-Segment und aktualisiert die ServiceRequest mit Zeitplanungsinfo.
        
        Args:
            segment (hl7.Segment): Das TQ1-Segment
            context (MappingContext): Aktueller Mapping-Kontext
            registry (MappingRegistry): Mapping-Registry
            
        Returns:
            Optional[Dict]: Aktualisierte ServiceRequest oder None
        """
        mappings = registry.get_mappings_for_segment('TQ1', 'ServiceRequest')
        
        service_requests = context.resource_map.get('ServiceRequest', {})
        if not service_requests:
            return None
        
        service_request_id = list(service_requests.keys())[0]
        service_request = service_requests[service_request_id]
        
        for mapping in mappings:
            if not mapping['fhir_attribute']:
                continue
            
            field_id = mapping['identifier']
            fhir_attr = mapping['fhir_attribute']
            
            if field_id == 'TQ1-4':
                if len(segment) > 4 and segment[4][0]:
                    start_datetime = self._format_datetime(segment[4][0])
                    if start_datetime:
                        if not hasattr(service_request, 'occurrenceTiming') or not service_request.occurrenceTiming:
                            from fhir.resources.R4B.timing import TimingRepeat
                            repeat = TimingRepeat()
                            service_request.occurrenceTiming = Timing(repeat=repeat)
                        elif not hasattr(service_request.occurrenceTiming, 'repeat') or not service_request.occurrenceTiming.repeat:
                            from fhir.resources.R4B.timing import TimingRepeat
                            service_request.occurrenceTiming.repeat = TimingRepeat()
                        
                        if not hasattr(service_request.occurrenceTiming.repeat, 'boundsPeriod') or not service_request.occurrenceTiming.repeat.boundsPeriod:
                            service_request.occurrenceTiming.repeat.boundsPeriod = Period()
                        service_request.occurrenceTiming.repeat.boundsPeriod.start = start_datetime
            
            elif field_id == 'TQ1-5':
                if len(segment) > 5 and segment[5][0]:
                    end_datetime = self._format_datetime(segment[5][0])
                    if end_datetime:
                        if not hasattr(service_request, 'occurrenceTiming') or not service_request.occurrenceTiming:
                            from fhir.resources.R4B.timing import TimingRepeat
                            repeat = TimingRepeat()
                            service_request.occurrenceTiming = Timing(repeat=repeat)
                        elif not hasattr(service_request.occurrenceTiming, 'repeat') or not service_request.occurrenceTiming.repeat:
                            from fhir.resources.R4B.timing import TimingRepeat
                            service_request.occurrenceTiming.repeat = TimingRepeat()
                        
                        if not hasattr(service_request.occurrenceTiming.repeat, 'boundsPeriod') or not service_request.occurrenceTiming.repeat.boundsPeriod:
                            service_request.occurrenceTiming.repeat.boundsPeriod = Period()
                        service_request.occurrenceTiming.repeat.boundsPeriod.end = end_datetime
            
            elif field_id == 'TQ1-6':
                if len(segment) > 6 and segment[6][0]:
                    duration = self._parse_duration(segment[6][0])
                    if duration:
                        if not hasattr(service_request, 'occurrenceTiming') or not service_request.occurrenceTiming:
                            from fhir.resources.R4B.timing import TimingRepeat
                            repeat = TimingRepeat()
                            service_request.occurrenceTiming = Timing(repeat=repeat)
                        elif not hasattr(service_request.occurrenceTiming, 'repeat') or not service_request.occurrenceTiming.repeat:
                            from fhir.resources.R4B.timing import TimingRepeat
                            service_request.occurrenceTiming.repeat = TimingRepeat()
                        service_request.occurrenceTiming.repeat.boundsDuration = duration
            
            elif field_id == 'TQ1-9':
                if len(segment) > 9 and segment[9][0]:
                    priority_code = str(segment[9][0])
                    if priority_code:
                        service_request.priority = priority_code
            
            elif field_id == 'TQ1-11':
                if len(segment) > 11 and segment[11][0]:
                    instruction_text = str(segment[11][0])
                    if instruction_text:
                        if not hasattr(service_request, 'note') or not service_request.note:
                            service_request.note = []
                        from fhir.resources.R4B.annotation import Annotation
                        note = Annotation(text=instruction_text)
                        service_request.note.append(note)
        
        return service_request
    
    def _format_datetime(self, dt_str: str) -> str:
        """
        Formatiert ein HL7-Datum/Zeit zu einem FHIR-Datum/Zeit.
        
        Args:
            dt_str (str): HL7-Datum/Zeit-String
            
        Returns:
            str: Formatierter FHIR-Datum/Zeit-String
        """
        if not dt_str:
            return None
        
        if len(dt_str) == 14:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:{dt_str[12:14]}"
        elif len(dt_str) == 12:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:00"
        elif len(dt_str) == 8:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}"
        
        return dt_str
    
    def _parse_duration(self, duration_str: str) -> dict:
        """
        Parsiert ein HL7-Dauer zu einem FHIR-Dauerobjekt.
        
        Args:
            duration_str (str): HL7-Dauer-String
            
        Returns:
            dict: FHIR-Dauerobjekt oder None
        """
        if not duration_str:
            return None
        
        parts = str(duration_str).split('^')
        if len(parts) >= 2:
            try:
                value = float(parts[0])
                unit = parts[1].lower()
                
                unit_map = {
                    'h': 'h',
                    'hour': 'h',
                    'hours': 'h',
                    'min': 'min',
                    'minute': 'min',
                    'minutes': 'min',
                    'd': 'd',
                    'day': 'd',
                    'days': 'd'
                }
                
                ucum_unit = unit_map.get(unit, unit)
                
                return {
                    'value': value,
                    'unit': ucum_unit,
                    'system': 'http://unitsofmeasure.org'
                }
            except ValueError:
                pass
        
        return {
            'value': 1,
            'unit': 'unknown',
            'system': 'http://unitsofmeasure.org'
        }

class DG1ToConditionHandler(BaseSegmentHandler):
    """
    Handler für DG1 → Condition-Mapping.
    """
    
    @classmethod
    def can_handle(cls, segment_name: str, context: SimpleResourceContext) -> bool:
        """
        Prüft, ob der Handler für DG1-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context (MappingContext): Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'DG1'
    
    def handle(self, segment: hl7.Segment, context: SimpleResourceContext, registry: MappingRegistry) -> Optional[Dict]:
        """
        Verarbeitet das DG1-Segment und erstellt ein Condition-Objekt.
        
        Args:
            segment (hl7.Segment): Das DG1-Segment
            context (MappingContext): Aktueller Mapping-Kontext
            registry (MappingRegistry): Mapping-Registry
            
        Returns:
            Optional[Dict]: Erstelltes Condition-Objekt
        """
        mappings = registry.get_mappings_for_segment('DG1', 'Condition')
        
        # Create placeholder patient reference - will be replaced by proper bundle temp ID
        placeholder_patient_ref = Reference(reference="placeholder-patient")
        
        condition = Condition(
            code=CodeableConcept(),
            subject=placeholder_patient_ref
        )
        
        for mapping in mappings:
            if not mapping['fhir_attribute']:
                continue
            
            field_id = mapping['identifier']
            fhir_attr = mapping['fhir_attribute']
            
            if field_id == 'DG1-3':
                if len(segment) > 3 and len(segment[3]) > 0 and len(segment[3][0]) > 0:
                    diagnosis_code = str(segment[3][0][0]) if len(segment[3][0]) > 0 else ''
                    diagnosis_text = str(segment[3][0][1]) if len(segment[3][0]) > 1 else ''
                    
                    if diagnosis_code or diagnosis_text:
                        coding = Coding(
                            code=diagnosis_code,
                            system="http://terminology.hl7.org/CodeSystem/icd-10",
                            display=diagnosis_text
                        )
                        condition.code.coding = [coding]
                        condition.code.text = diagnosis_text if diagnosis_text else diagnosis_code
                        
                        type_coding = Coding(
                            system="http://terminology.hl7.org/CodeSystem/v2-0203",
                            code="DG1",
                            display="Diagnosis"
                        )
                        type_concept = CodeableConcept(coding=[type_coding])
                        identifier = Identifier(type=type_concept, value=diagnosis_code)
                        condition.identifier = [identifier]
            
            elif field_id == 'DG1-4':
                if len(segment) > 4 and segment[4][0]:
                    if not condition.code.text:
                        condition.code.text = str(segment[4][0])
            
            elif field_id == 'DG1-5':
                if len(segment) > 5 and segment[5][0]:
                    onset_datetime = self._format_datetime(segment[5][0])
                    if onset_datetime:
                        condition.onsetDateTime = onset_datetime
            
            elif field_id == 'DG1-16':
                # DG1-16: Diagnosing Clinician (XCN) -> asserter(Practitioner)
                if len(segment) > 16 and segment[16]:
                    data_type_mapping = mapping.get('data_type_mapping', '')
                    
                    if data_type_mapping == 'XCN[Practitioner]':
                        # Use CSV-driven datatype processing
                        print(f"   Processing DG1-16 using {data_type_mapping}")
                        practitioner = registry.process_datatype_mapping(
                            data_type_mapping, 
                            segment[16], 
                            context
                        )
                        
                        if practitioner:
                            # Create reference to the newly created Practitioner
                            condition.asserter = Reference(reference=f"urn:uuid:{practitioner.id}")
                            print(f"   Set Condition.asserter to Practitioner/{practitioner.id}")
                    else:
                        # Fallback to old logic if no CSV mapping found
                        print(f"   Warning: No XCN[Practitioner] mapping found for DG1-16, using fallback")
                        if len(segment[16]) > 0 and len(segment[16][0]) > 0:
                            clinician_id = str(segment[16][0][0]) if len(segment[16][0]) > 0 else ''
                            clinician_name = str(segment[16][0][1]) if len(segment[16][0]) > 1 else ''
                            
                            if clinician_id or clinician_name:
                                asserter_ref = Reference(
                                    reference=f"Practitioner/{clinician_id}" if clinician_id else None,
                                    display=clinician_name if clinician_name else None
                                )
                                condition.asserter = asserter_ref
            
            elif field_id == 'DG1-19':
                if len(segment) > 19 and segment[19][0]:
                    recorded_date = self._format_datetime(segment[19][0])
                    if recorded_date:
                        condition.recordedDate = recorded_date
            
            elif field_id == 'DG1-20':
                if len(segment) > 20 and segment[20][0]:
                    identifier_value = str(segment[20][0])
                    if identifier_value:
                        type_coding = Coding(
                            system="http://terminology.hl7.org/CodeSystem/v2-0203",
                            code="DG1",
                            display="Diagnosis"
                        )
                        type_concept = CodeableConcept(coding=[type_coding])
                        identifier = Identifier(type=type_concept, value=identifier_value)
                        condition.identifier = [identifier]
            
            elif field_id == 'DG1-21':
                if len(segment) > 21 and segment[21][0]:
                    action_code = str(segment[21][0])
                    if action_code == 'D':
                        condition.verificationStatus = CodeableConcept(
                            coding=[Coding(
                                system="http://terminology.hl7.org/CodeSystem/condition-ver-status",
                                code="entered-in-error",
                                display="Entered in Error"
                            )]
                        )
        
        context.add_resource('Condition', condition)
        return condition
    
    def _format_datetime(self, dt_str: str) -> str:
        """
        Formatiert ein HL7-Datum/Zeit zu einem FHIR-Datum/Zeit.
        
        Args:
            dt_str (str): HL7-Datum/Zeit-String
            
        Returns:
            str: Formatierter FHIR-Datum/Zeit-String
        """
        if not dt_str:
            return None
        
        if len(dt_str) == 14:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:{dt_str[12:14]}"
        elif len(dt_str) == 12:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:00"
        elif len(dt_str) == 8:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}"
        
        return dt_str

class ORCToServiceRequestHandler(BaseSegmentHandler):
    """
    Handler für ORC → ServiceRequest-Mapping.
    """
    
    @classmethod
    def can_handle(cls, segment_name: str, context: SimpleResourceContext) -> bool:
        """
        Prüft, ob der Handler für ORC-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context (MappingContext): Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'ORC'
    
    def handle(self, segment: hl7.Segment, context: SimpleResourceContext, registry: MappingRegistry) -> Optional[Dict]:
        """
        Verarbeitet das ORC-Segment und erstellt ein ServiceRequest-Objekt.
        
        Args:
            segment (hl7.Segment): Das ORC-Segment
            context (MappingContext): Aktueller Mapping-Kontext
            registry (MappingRegistry): Mapping-Registry
            
        Returns:
            Optional[Dict]: Erstelltes ServiceRequest-Objekt
        """
        mappings = registry.get_mappings_for_segment('ORC', 'ServiceRequest')
        
        # Create placeholder patient reference - will be replaced by proper bundle temp ID
        placeholder_patient_ref = Reference(reference="placeholder-patient")
        
        service_request = ServiceRequest(
            status="active",
            intent="order",
            identifier=[],
            subject=placeholder_patient_ref
        )
        
        for mapping in mappings:
            if not mapping['fhir_attribute']:
                continue
            
            field_id = mapping['identifier']
            fhir_attr = mapping['fhir_attribute']
            
            if field_id == 'ORC-2':
                if fhir_attr == 'identifier[1]' and len(segment) > 2 and segment[2][0]:
                    service_request.id = segment[2][0]
                    type_coding = Coding(system="http://terminology.hl7.org/CodeSystem/v2-0203", code="PLAC", display="Placer")
                    type_concept = CodeableConcept(coding=[type_coding])
                    identifier = Identifier(type=type_concept, value=segment[2][0])
                    service_request.identifier.append(identifier)
            
            elif field_id == 'ORC-3':
                if fhir_attr == 'identifier[2]' and len(segment) > 3 and segment[3][0]:
                    type_coding = Coding(system="http://terminology.hl7.org/CodeSystem/v2-0203", code="FILL", display="Filler")
                    type_concept = CodeableConcept(coding=[type_coding])
                    identifier = Identifier(type=type_concept, value=segment[3][0])
                    service_request.identifier.append(identifier)
            
            elif field_id == 'ORC-7':
                if len(segment) > 7 and segment[7][0]:
                    pass
            
            elif field_id == 'ORC-12':
                if len(segment) > 12 and len(segment[12]) > 0 and len(segment[12][0]) > 0:
                    provider_id = str(segment[12][0][0]) if len(segment[12][0]) > 0 else ''
                    provider_name = str(segment[12][0][1]) if len(segment[12][0]) > 1 else ''
                    
                    if provider_id or provider_name:
                        requester_ref = Reference(reference=f"Practitioner/{provider_id}" if provider_id else None, display=provider_name if provider_name else None)
                        service_request.requester = requester_ref
        
        context.add_resource('ServiceRequest', service_request)
        return service_request

class OBRToServiceRequestHandler(BaseSegmentHandler):
    """
    Handler für OBR → ServiceRequest-Mapping.
    """
    
    @classmethod
    def can_handle(cls, segment_name: str, context: SimpleResourceContext) -> bool:
        """
        Prüft, ob der Handler für OBR-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context (MappingContext): Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'OBR'
    
    def handle(self, segment: hl7.Segment, context: SimpleResourceContext, registry: MappingRegistry) -> Optional[Dict]:
        """
        Verarbeitet das OBR-Segment und aktualisiert die ServiceRequest.
        
        Args:
            segment (hl7.Segment): Das OBR-Segment
            context (MappingContext): Aktueller Mapping-Kontext
            registry (MappingRegistry): Mapping-Registry
            
        Returns:
            Optional[Dict]: Aktualisierte ServiceRequest oder None
        """
        mappings = registry.get_mappings_for_segment('OBR', 'ServiceRequest')
        
        service_requests = context.resource_map.get('ServiceRequest', {})
        if not service_requests:
            return None
        
        service_request_id = list(service_requests.keys())[0]
        service_request = service_requests[service_request_id]
        
        for mapping in mappings:
            if not mapping['fhir_attribute']:
                continue
            
            field_id = mapping['identifier']
            fhir_attr = mapping['fhir_attribute']
            
            if field_id == 'OBR-4':
                if len(segment) > 4 and segment[4][0]:
                    code_parts = str(segment[4][0]).split('^')
                    coding = Coding(
                        code=code_parts[0] if len(code_parts) > 0 else '',
                        system='urn:oid:2.16.840.1.113883.6.96',
                        display=code_parts[1] if len(code_parts) > 1 else ''
                    )
                    code_concept = CodeableConcept(
                        coding=[coding],
                        text=code_parts[1] if len(code_parts) > 1 else code_parts[0] if len(code_parts) > 0 else ''
                    )
                    service_request.code = code_concept
            
            elif field_id == 'OBR-6':
                if len(segment) > 6 and segment[6][0]:
                    requested_datetime = self._format_datetime(segment[6][0])
                    if requested_datetime:
                        if hasattr(service_request, 'occurrenceTiming') and service_request.occurrenceTiming:
                            if (hasattr(service_request.occurrenceTiming, 'repeat') and 
                                service_request.occurrenceTiming.repeat and
                                hasattr(service_request.occurrenceTiming.repeat, 'boundsPeriod') and
                                service_request.occurrenceTiming.repeat.boundsPeriod):
                                service_request.occurrenceTiming.repeat.boundsPeriod.start = requested_datetime
                        else:
                            service_request.occurrenceDateTime = requested_datetime
            
            elif field_id == 'OBR-7':
                if len(segment) > 7 and segment[7][0]:
                    if not hasattr(service_request, 'note') or not service_request.note:
                        service_request.note = []
                    from fhir.resources.R4B.annotation import Annotation
                    note = Annotation(text=f"Observation Date/Time: {segment[7][0]}")
                    service_request.note.append(note)
            
            elif field_id == 'OBR-16':
                if len(segment) > 16 and len(segment[16]) > 0 and len(segment[16][0]) > 0:
                    provider_id = str(segment[16][0][0]) if len(segment[16][0]) > 0 else ''
                    provider_name = str(segment[16][0][1]) if len(segment[16][0]) > 1 else ''
                    
                    if provider_id or provider_name:
                        requester_ref = Reference(reference=f"Practitioner/{provider_id}" if provider_id else None, display=provider_name if provider_name else None)
                        service_request.requester = requester_ref
            
            elif field_id == 'OBR-31':
                if len(segment) > 31 and segment[31][0]:
                    if not hasattr(service_request, 'reasonCode') or not service_request.reasonCode:
                        service_request.reasonCode = []
                    reason_concept = CodeableConcept(text=str(segment[31][0]))
                    service_request.reasonCode.append(reason_concept)
        
        return service_request
    
    def _format_datetime(self, dt_str: str) -> str:
        """
        Formatiert ein HL7-Datum/Zeit zu einem FHIR-Datum/Zeit.
        
        Args:
            dt_str (str): HL7-Datum/Zeit-String
            
        Returns:
            str: Formatierter FHIR-Datum/Zeit-String
        """
        if not dt_str:
            return None
        
        if len(dt_str) == 14:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:{dt_str[12:14]}"
        elif len(dt_str) == 12:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:00"
        elif len(dt_str) == 8:
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}"
        
        return dt_str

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
    
    # Second pass: Update references to use the new temp IDs  
    print("   Updating references to use proper temp UUIDs...")
    print(f"   Available temp ID mappings: {final_temp_id_mapping}")
    
    # Find Patient and Encounter temp IDs
    patient_temp_id = None
    encounter_temp_id = None
    for old_temp_id, new_temp_id in final_temp_id_mapping.items():
        # Find Patient temp ID
        for resource_type in ["Patient"]:
            if resource_type in context.resource_map:
                for temp_id, resource in context.resource_map[resource_type].items():
                    if temp_id == old_temp_id:
                        patient_temp_id = new_temp_id
                        print(f"   Found Patient temp ID: {patient_temp_id}")
                        break
        # Find Encounter temp ID  
        for resource_type in ["Encounter"]:
            if resource_type in context.resource_map:
                for temp_id, resource in context.resource_map[resource_type].items():
                    if temp_id == old_temp_id:
                        encounter_temp_id = new_temp_id
                        print(f"   Found Encounter temp ID: {encounter_temp_id}")
                        break
    
            # Update placeholder references to proper bundle temp UUIDs
        for entry in builder.entries:
            resource = entry["resource"]
            resource_type = resource.get("resourceType")
            
            print(f"   Processing {resource_type} resource...")
            
            # Update placeholder subject references in ServiceRequest, Condition, and Encounter to point to Patient
            if resource_type in ["ServiceRequest", "Condition", "Encounter"] and "subject" in resource:
                current_ref = resource["subject"].get("reference", "")
                print(f"     Current subject reference: {current_ref}")
                if current_ref == "placeholder-patient" and patient_temp_id:
                    resource["subject"]["reference"] = patient_temp_id
                    print(f"     ✅ Updated {resource_type} subject reference: {current_ref} → {patient_temp_id}")
                elif current_ref and current_ref != "placeholder-patient":
                    print(f"     ⚠️ Unexpected reference format: {current_ref}")
                else:
                    print(f"     ❌ No Patient temp ID found to update reference")
            
            # Update placeholder encounter references in ServiceRequest to point to Encounter
            if resource_type == "ServiceRequest" and "encounter" in resource:
                current_ref = resource["encounter"].get("reference", "")
                print(f"     Current encounter reference: {current_ref}")
                if current_ref == "placeholder-encounter" and encounter_temp_id:
                    resource["encounter"]["reference"] = encounter_temp_id
                    print(f"     ✅ Updated ServiceRequest encounter reference: {current_ref} → {encounter_temp_id}")
                elif current_ref and current_ref != "placeholder-encounter":
                    print(f"     ⚠️ Unexpected encounter reference format: {current_ref}")
                elif encounter_temp_id:
                    print(f"     ❌ No encounter reference to update")
    
    # Update our mapping to use the final temp IDs
    temp_id_mapping = final_temp_id_mapping
    
    # Build final bundle
    bundle = builder.build()
    print(f"Bundle created with {len(bundle.get('entry', []))} entries")
    
    # Debug: Show bundle structure
    for i, entry in enumerate(bundle.get('entry', [])):
        resource_type = entry.get('resource', {}).get('resourceType', 'Unknown')
        method = entry.get('request', {}).get('method', 'Unknown')
        url = entry.get('request', {}).get('url', 'Unknown')
        temp_id = entry.get('fullUrl', 'Unknown')
        print(f"   Entry {i+1}: {resource_type} - {method} {url} - {temp_id}")
    
    # Send bundle to FHIR client with duplicate detection enabled
    print("\n=== SENDING TO FHIR SERVER WITH DUPLICATE DETECTION ===")
    fhir_response = client.send_transaction_with_duplicate_detection(bundle)
    
    # Erstelle Ergebnis
    if fhir_response.success:
        print(f"✅ Transaction successful!")
        print(f"   Created: {fhir_response.created_count} resources")
        print(f"   Updated: {fhir_response.updated_count} resources")
        print(f"   Resource ID mapping: {len(fhir_response.temp_to_actual_mapping)} mappings")
        
        # Debug: Show resource mappings
        for temp_id, actual_id in fhir_response.temp_to_actual_mapping.items():
            print(f"   {temp_id} → {actual_id}")
    else:
        print(f"❌ Transaction failed!")
        for error in fhir_response.errors:
            print(f"   Error: {error}")
    
    result = {
        "success": fhir_response.success,
        "message": "HL7 message processed successfully" if fhir_response.success else "FHIR transaction failed",
        "trace_id": trace_id,
        "resources_created": fhir_response.created_count,
        "resources_updated": fhir_response.updated_count,
        "resource_mapping": fhir_response.temp_to_actual_mapping,
        "bundle_response": {
            "temp_to_actual_mapping": fhir_response.temp_to_actual_mapping,
            "resources": fhir_response.resources,
            "created_count": fhir_response.created_count,
            "updated_count": fhir_response.updated_count
        }
    }
    
    return result

def map_to_fhir_patient_from_conceptmap(parser_patient, patient_id=None):
    """
    Legacy-Funktion - verwende process_message stattdessen.
    """
    if not patient_id:
        patient_id = str(uuid.uuid4())
    
    patient = {
        "resourceType": "Patient",
        "id": patient_id,
        "name": [{
            "family": parser_patient.get("lastname", ""),
            "given": [parser_patient.get("firstname", "")]
        }],
        "birthDate": parser_patient.get("birthdate", ""),
        "gender": parser_patient.get("gender", "unknown")
    }
    return patient

def map_to_fhir_procedure_from_conceptmap(parser_operation, patient_id=None):
    """
    Legacy-Funktion - verwende process_message stattdessen.
    """
    procedure = {
        "resourceType": "Procedure",
        "status": "completed",
        "code": {"text": parser_operation.get("description", "")},
        "subject": {"reference": f"Patient/{patient_id}" if patient_id else None},
        "performedPeriod": {
            "start": parser_operation.get("start_time", ""),
            "end": parser_operation.get("end_time", "")
        }
    }
    return procedure

if __name__ == "__main__":
    registry = MappingRegistry()
    
    hl7_str = """MSH|^~\&|OP_SYSTEM|HOSPITAL|PMS|HOSPITAL|20250723125942||OMG^O19|MSG000001|P|2.5|||||||
PID|1||5355598860^^^HOSPITAL||Koch^Agnes^^^^||19720723|M|||Lachmannweg 36^^Ludwigsburg^^45399^DE||07486500910|||||||||||||||||
PV1|1|I|OP^^^|||||8658^Gustav Neureuther|||||||||||||||||805868|||||||||||||||||||||||||20250723|
ORC|NW|OP-2025-46873||||||202507231259|||8658^Gustav Neureuther||+49(0)9586872909|"""
    
    try:
        hl7_message = hl7.parse(hl7_str)
        resources = process_message(hl7_message, registry)
        
        print("Generated FHIR Resources:")
        for resource in resources:
            print(f"- {resource['resourceType']}: {resource['id']}")
        
    except Exception as e:
        print(f"Error processing message: {e}")
