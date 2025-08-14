import os
import csv
import uuid
from typing import Dict, List, Any, Optional
import hl7

from fhir.resources.R4B.encounter import Encounter, EncounterParticipant
from fhir.resources.R4B.coding import Coding
from fhir.resources.R4B.codeableconcept import CodeableConcept
from fhir.resources.R4B.reference import Reference
from fhir.resources.R4B.identifier import Identifier
from fhir.resources.R4B.period import Period

class PV1ToEncounterHandler:
    """
    Handler für PV1 → Encounter-Mapping using CSV-driven approach.
    """
    
    def __init__(self):
        """Initialize handler with PV1-specific CSV mappings."""
        self.mappings = self._load_pv1_mappings()
        self.datatype_mappings = {}  # Will be loaded on demand
    
    @classmethod
    def can_handle(cls, segment_name: str, context) -> bool:
        """
        Prüft, ob der Handler für PV1-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context: Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'PV1'
    
    def _load_pv1_mappings(self) -> List[Dict]:
        """Load PV1-specific CSV mappings."""
        mappings = []
        base_path = os.path.join(os.path.dirname(__file__), '..', 'mapping_tables/v2-to-fhir/mappings/segments')
        csv_file = os.path.join(base_path, 'HL7 Segment - FHIR R4_ PV1[Encounter] - PV1.csv')
        
        try:
            with open(csv_file, 'r', encoding='utf-8') as csvfile:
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
                        
            print(f"PV1ToEncounterHandler: Loaded {len(mappings)} PV1 mappings")
        except Exception as e:
            print(f"Error loading PV1 mappings: {e}")
        
        return mappings
    
    def handle(self, segment: hl7.Segment, context, registry) -> Optional[Encounter]:
        """
        Process PV1 segment using CSV-driven mappings to create Encounter resource.
        
        Args:
            segment (hl7.Segment): The PV1 segment
            context: Current mapping context
            registry: Mapping registry (not used, handler loads its own mappings)
            
        Returns:
            Optional[Encounter]: Created Encounter FHIR resource
        """
        print(f"   PV1ToEncounterHandler processing segment with {len(self.mappings)} mappings")
        
        # Initialize Encounter with minimal required fields
        encounter_data = {
            "resourceType": "Encounter",
            "status": "in-progress",
            "class": {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                "code": "IMP",
                "display": "Inpatient Encounter"
            },
            "subject": {
                "reference": "placeholder-patient"
            },
            "identifier": [],
            "participant": []
        }
        
        # Process each CSV mapping
        for mapping in self.mappings:
            field_id = mapping['identifier']
            fhir_attribute = mapping['fhir_attribute']
            data_type_mapping = mapping.get('Data Type Mapping', '')
            
            if not fhir_attribute:
                continue
                
            print(f"   Processing {field_id} -> {fhir_attribute}")
            
            # Extract field number (e.g., "PV1-19" -> 19)
            try:
                field_num = int(field_id.split('-')[1])
            except (IndexError, ValueError):
                print(f"   Warning: Invalid field ID format: {field_id}")
                continue
            
            # Check if segment has this field
            if len(segment) <= field_num:
                continue
                
            field_data = segment[field_num]
            if not field_data:
                continue
            
            # Process based on FHIR attribute
            if fhir_attribute.startswith('identifier'):
                self._process_identifier_field(encounter_data, field_data, field_id, data_type_mapping)
            
            elif fhir_attribute == 'class':
                self._process_class_field(encounter_data, field_data, field_id)
            
            elif fhir_attribute.startswith('participant') and 'XCN[Practitioner]' in data_type_mapping:
                self._process_participant_field(encounter_data, field_data, field_id, data_type_mapping, context, registry)
            
            elif fhir_attribute.startswith('period'):
                self._process_period_field(encounter_data, field_data, field_id, fhir_attribute)
            
            elif fhir_attribute == 'status':
                self._process_status_field(encounter_data, field_data, field_id)
        
        # Create FHIR Encounter resource object
        try:
            encounter = Encounter(**encounter_data)
            encounter.id = context.get_temp_id('Encounter')
            
            print(f"   Created Encounter with {len(encounter.identifier) if encounter.identifier else 0} identifiers")
            if encounter.identifier:
                for ident in encounter.identifier:
                    print(f"     Identifier: {ident.value} (type: {getattr(ident.type, 'text', 'unknown') if ident.type else 'none'})")
            
            context.add_resource('Encounter', encounter)
            return encounter
            
        except Exception as e:
            print(f"   Error creating Encounter resource: {e}")
            return None
    
    def _process_identifier_field(self, encounter_data: Dict, field_data, field_id: str, data_type_mapping: str):
        """Process identifier fields (PV1-19, PV1-50, etc.)"""
        try:
            # Handle CX datatype: ID^CheckDigit^CheckDigitScheme^AssigningAuthority
            if hasattr(field_data, '__len__') and len(field_data) > 0:
                # For simple fields like PV1-19 (Visit Number), use the whole field
                identifier_value = str(field_data[0]) if field_data[0] else ''
                
                if identifier_value:
                    # Determine identifier type based on field
                    if field_id == 'PV1-19':  # Visit Number
                        identifier = {
                            "value": identifier_value,
                            "type": {
                                "coding": [{
                                    "system": "http://terminology.hl7.org/CodeSystem/v2-0203",
                                    "code": "VN",
                                    "display": "visit number"
                                }]
                            }
                        }
                    else:
                        identifier = {
                            "value": identifier_value,
                            "system": "http://hospital.local/encounter-id"
                        }
                    
                    encounter_data["identifier"].append(identifier)
                    print(f"     Added identifier: {identifier_value} ({field_id})")
        except Exception as e:
            print(f"     Error processing identifier {field_id}: {e}")
    
    def _process_class_field(self, encounter_data: Dict, field_data, field_id: str):
        """Process class field (PV1-2)"""
        try:
            if field_data and len(field_data) > 0:
                class_code = str(field_data[0]) if field_data[0] else ''
                if class_code:
                    class_map = {
                        'I': {'code': 'IMP', 'display': 'Inpatient Encounter'},
                        'O': {'code': 'AMB', 'display': 'Ambulatory'},
                        'E': {'code': 'EMER', 'display': 'Emergency'}
                    }
                    mapped_class = class_map.get(class_code.upper(), {'code': 'IMP', 'display': 'Inpatient Encounter'})
                    encounter_data["class"]["code"] = mapped_class["code"]
                    encounter_data["class"]["display"] = mapped_class["display"]
                    print(f"     Added class: {mapped_class['code']}")
        except Exception as e:
            print(f"     Error processing class {field_id}: {e}")
    
    def _process_participant_field(self, encounter_data: Dict, field_data, field_id: str, data_type_mapping: str, context, registry):
        """Process participant fields that reference practitioners (PV1-7, PV1-8, PV1-9, etc.)"""
        try:
            # Determine participant type based on field
            participant_type_map = {
                'PV1-7': {'code': 'ATND', 'display': 'attender'},
                'PV1-8': {'code': 'REF', 'display': 'referrer'},
                'PV1-9': {'code': 'CON', 'display': 'consultant'},
                'PV1-17': {'code': 'ADM', 'display': 'admitter'}
            }
            
            participant_type = participant_type_map.get(field_id, {'code': 'PART', 'display': 'participant'})
            
            if 'XCN[Practitioner]' in data_type_mapping and registry:
                # Use CSV-driven datatype processing
                print(f"     Processing {field_id} using {data_type_mapping}")
                practitioner = registry.process_datatype_mapping(data_type_mapping, field_data, context)
                
                if practitioner:
                    participant = {
                        "type": [{
                            "coding": [{
                                "system": "http://terminology.hl7.org/CodeSystem/v3-ParticipationType",
                                "code": participant_type["code"],
                                "display": participant_type["display"]
                            }]
                        }],
                        "individual": {
                            "reference": f"urn:uuid:{practitioner.id}"
                        }
                    }
                    encounter_data["participant"].append(participant)
                    print(f"     Added participant: {participant_type['display']} (Practitioner/{practitioner.id})")
            else:
                # Fallback processing for XCN fields
                if hasattr(field_data, '__len__') and len(field_data) > 0:
                    if hasattr(field_data[0], '__len__') and len(field_data[0]) > 0:
                        practitioner_id = str(field_data[0][0]) if len(field_data[0]) > 0 and field_data[0][0] else ''
                        practitioner_name = str(field_data[0][1]) if len(field_data[0]) > 1 and field_data[0][1] else ''
                        
                        if practitioner_id or practitioner_name:
                            participant = {
                                "type": [{
                                    "coding": [{
                                        "system": "http://terminology.hl7.org/CodeSystem/v3-ParticipationType",
                                        "code": participant_type["code"],
                                        "display": participant_type["display"]
                                    }]
                                }],
                                "individual": {
                                    "reference": f"Practitioner/{practitioner_id}" if practitioner_id else None,
                                    "display": practitioner_name if practitioner_name else None
                                }
                            }
                            encounter_data["participant"].append(participant)
                            print(f"     Added fallback participant: {participant_type['display']} ({practitioner_id or practitioner_name})")
        except Exception as e:
            print(f"     Error processing participant {field_id}: {e}")
    
    def _process_period_field(self, encounter_data: Dict, field_data, field_id: str, fhir_attribute: str):
        """Process period fields (PV1-44: admit, PV1-45: discharge)"""
        try:
            if field_data and len(field_data) > 0:
                datetime_str = str(field_data[0]) if field_data[0] else ''
                if datetime_str:
                    formatted_datetime = self._format_datetime(datetime_str)
                    if formatted_datetime:
                        if "period" not in encounter_data:
                            encounter_data["period"] = {}
                        
                        if "period.start" in fhir_attribute or field_id == 'PV1-44':
                            encounter_data["period"]["start"] = formatted_datetime
                            print(f"     Added admit time: {formatted_datetime}")
                        elif "period.end" in fhir_attribute or field_id == 'PV1-45':
                            encounter_data["period"]["end"] = formatted_datetime
                            encounter_data["status"] = "finished"
                            print(f"     Added discharge time: {formatted_datetime}")
        except Exception as e:
            print(f"     Error processing period {field_id}: {e}")
    
    def _process_status_field(self, encounter_data: Dict, field_data, field_id: str):
        """Process status field"""
        try:
            # Status is usually determined by presence of discharge date/time
            # This is handled in _process_period_field
            pass
        except Exception as e:
            print(f"     Error processing status {field_id}: {e}")
    
    def _format_datetime(self, dt_str: str) -> str:
        """
        Formatiert ein HL7-Datum/Zeit zu einem FHIR-Datum/Zeit.
        
        Args:
            dt_str (str): HL7-Datum/Zeit-String
            
        Returns:
            str: Formatierter FHIR-Datum/Zeit-String mit Zeitzone
        """
        if not dt_str:
            return None
        
        # Add timezone offset for Germany (UTC+2 in summer, UTC+1 in winter)
        # For simplicity, we'll use UTC+2 (summer time) as default
        timezone_offset = "+02:00"
        
        if len(dt_str) == 14:  # YYYYMMDDHHMMSS
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:{dt_str[12:14]}{timezone_offset}"
        elif len(dt_str) == 12:  # YYYYMMDDHHMM
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}T{dt_str[8:10]}:{dt_str[10:12]}:00{timezone_offset}"
        elif len(dt_str) == 8:   # YYYYMMDD
            return f"{dt_str[:4]}-{dt_str[4:6]}-{dt_str[6:8]}"
        
        return dt_str
