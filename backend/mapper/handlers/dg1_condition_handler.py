import os
import csv
import uuid
from typing import Dict, List, Any, Optional
import hl7

from fhir.resources.R4B.condition import Condition
from fhir.resources.R4B.codeableconcept import CodeableConcept
from fhir.resources.R4B.coding import Coding
from fhir.resources.R4B.identifier import Identifier
from fhir.resources.R4B.reference import Reference

class DG1ToConditionHandler:
    """
    Handler für DG1 → Condition-Mapping using CSV-driven approach.
    """
    
    def __init__(self):
        """Initialize handler with DG1-specific CSV mappings."""
        self.mappings = self._load_dg1_mappings()
        self.datatype_mappings = {}  # Will be loaded on demand
    
    def _load_dg1_mappings(self) -> List[Dict]:
        """Load DG1-specific CSV mappings."""
        mappings = []
        base_path = os.path.join(os.path.dirname(__file__), '..', 'mapping_tables/v2-to-fhir/mappings/segments')
        csv_file = os.path.join(base_path, 'HL7 Segment - FHIR R4_ DG1[Condition] - Sheet1.csv')
        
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
                        
            print(f"DG1ToConditionHandler: Loaded {len(mappings)} DG1 mappings")
        except Exception as e:
            print(f"Error loading DG1 mappings: {e}")
        
        return mappings
    
    @classmethod
    def can_handle(cls, segment_name: str, context) -> bool:
        """
        Prüft, ob der Handler für DG1-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context: Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'DG1'
    
    def handle(self, segment: hl7.Segment, context, registry) -> Optional[Condition]:
        """
        Process DG1 segment using CSV-driven mappings to create Condition resource.
        
        Args:
            segment (hl7.Segment): The DG1 segment
            context: Current mapping context
            registry: Mapping registry (not used, handler loads its own mappings)
            
        Returns:
            Optional[Condition]: Created Condition FHIR resource
        """
        print(f"   DG1ToConditionHandler processing segment with {len(self.mappings)} mappings")
        
        # Initialize Condition with minimal required fields
        condition_data = {
            "resourceType": "Condition",
            "subject": {
                "reference": "placeholder-patient"
            },
            "code": {},
            "identifier": []
        }
        
        # Process each CSV mapping
        for mapping in self.mappings:
            field_id = mapping['identifier']
            fhir_attribute = mapping['fhir_attribute']
            data_type_mapping = mapping.get('Data Type Mapping', '')
            
            if not fhir_attribute:
                continue
                
            print(f"   Processing {field_id} -> {fhir_attribute}")
            
            # Extract field number (e.g., "DG1-3" -> 3)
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
            if 'code' in fhir_attribute and field_id == 'DG1-3':
                self._process_diagnosis_code_field(condition_data, field_data, field_id)
            
            elif 'onsetDateTime' in fhir_attribute:
                self._process_onset_field(condition_data, field_data, field_id)
            
            elif 'recordedDate' in fhir_attribute:
                self._process_recorded_date_field(condition_data, field_data, field_id)
            
            elif 'asserter' in fhir_attribute and 'XCN[Practitioner]' in data_type_mapping:
                self._process_asserter_field(condition_data, field_data, field_id, data_type_mapping, context, registry)
            
            elif 'verificationStatus' in fhir_attribute:
                self._process_verification_status_field(condition_data, field_data, field_id)
        
        # Create FHIR Condition resource object
        try:
            condition = Condition(**condition_data)
            condition.id = context.get_temp_id('Condition')
            
            print(f"   Created Condition with code: {condition_data.get('code', {}).get('text', 'Unknown')}")
            
            context.add_resource('Condition', condition)
            return condition
            
        except Exception as e:
            print(f"   Error creating Condition resource: {e}")
            return None
    
    def _process_diagnosis_code_field(self, condition_data: Dict, field_data, field_id: str):
        """Process diagnosis code field (DG1-3: Diagnosis Code)"""
        try:
            # Handle CE format: Code^Display^CodeSystem
            if hasattr(field_data, '__len__') and len(field_data) > 0:
                if hasattr(field_data[0], '__len__') and len(field_data[0]) > 0:
                    diagnosis_code = str(field_data[0][0]) if len(field_data[0]) > 0 and field_data[0][0] else ''
                    diagnosis_text = str(field_data[0][1]) if len(field_data[0]) > 1 and field_data[0][1] else ''
                    code_system = str(field_data[0][2]) if len(field_data[0]) > 2 and field_data[0][2] else 'http://hl7.org/fhir/sid/icd-10'
                    
                    if diagnosis_code or diagnosis_text:
                        condition_data["code"] = {
                            "coding": [{
                                "code": diagnosis_code,
                                "display": diagnosis_text,
                                "system": code_system
                            }],
                            "text": diagnosis_text or diagnosis_code
                        }
                        
                        # Add identifier for the diagnosis
                        if diagnosis_code:
                            identifier = {
                                "value": diagnosis_code,
                                "type": {
                                    "coding": [{
                                        "system": "http://terminology.hl7.org/CodeSystem/v2-0203",
                                        "code": "DI",
                                        "display": "Diagnosis"
                                    }]
                                }
                            }
                            condition_data["identifier"].append(identifier)
                        
                        print(f"     Added diagnosis code: {diagnosis_code} - {diagnosis_text}")
        except Exception as e:
            print(f"     Error processing diagnosis code {field_id}: {e}")
    
    def _process_onset_field(self, condition_data: Dict, field_data, field_id: str):
        """Process onset datetime field (DG1-5: Diagnosis Date/Time)"""
        try:
            if field_data and len(field_data) > 0:
                onset_str = str(field_data[0]) if field_data[0] else ''
                if onset_str:
                    formatted_datetime = self._format_datetime(onset_str)
                    if formatted_datetime:
                        condition_data["onsetDateTime"] = formatted_datetime
                        print(f"     Added onsetDateTime: {formatted_datetime}")
        except Exception as e:
            print(f"     Error processing onset {field_id}: {e}")
    
    def _process_recorded_date_field(self, condition_data: Dict, field_data, field_id: str):
        """Process recorded date field (DG1-19: Attestation Date/Time)"""
        try:
            if field_data and len(field_data) > 0:
                recorded_str = str(field_data[0]) if field_data[0] else ''
                if recorded_str:
                    formatted_datetime = self._format_datetime(recorded_str)
                    if formatted_datetime:
                        condition_data["recordedDate"] = formatted_datetime
                        print(f"     Added recordedDate: {formatted_datetime}")
        except Exception as e:
            print(f"     Error processing recorded date {field_id}: {e}")
    
    def _process_asserter_field(self, condition_data: Dict, field_data, field_id: str, data_type_mapping: str, context, registry):
        """Process asserter field that references practitioners (DG1-16, etc.)"""
        try:
            if 'XCN[Practitioner]' in data_type_mapping and registry:
                # Use CSV-driven datatype processing
                print(f"     Processing {field_id} using {data_type_mapping}")
                practitioner = registry.process_datatype_mapping(data_type_mapping, field_data, context)
                
                if practitioner:
                    condition_data["asserter"] = {
                        "reference": f"urn:uuid:{practitioner.id}"
                    }
                    print(f"     Added asserter: Practitioner/{practitioner.id}")
            else:
                # Fallback processing for XCN fields
                if hasattr(field_data, '__len__') and len(field_data) > 0:
                    if hasattr(field_data[0], '__len__') and len(field_data[0]) > 0:
                        practitioner_id = str(field_data[0][0]) if len(field_data[0]) > 0 and field_data[0][0] else ''
                        practitioner_name = str(field_data[0][1]) if len(field_data[0]) > 1 and field_data[0][1] else ''
                        
                        if practitioner_id or practitioner_name:
                            condition_data["asserter"] = {
                                "reference": f"Practitioner/{practitioner_id}" if practitioner_id else None,
                                "display": practitioner_name if practitioner_name else None
                            }
                            print(f"     Added fallback asserter: {practitioner_id or practitioner_name}")
        except Exception as e:
            print(f"     Error processing asserter {field_id}: {e}")
    
    def _process_verification_status_field(self, condition_data: Dict, field_data, field_id: str):
        """Process verification status field (DG1-21: Diagnosis Action Code)"""
        try:
            if field_data and len(field_data) > 0:
                action_code = str(field_data[0]) if field_data[0] else ''
                if action_code:
                    # Map HL7 action codes to FHIR verification status
                    status_map = {
                        'A': 'confirmed',        # Add
                        'D': 'entered-in-error', # Delete
                        'U': 'confirmed',        # Update
                        'C': 'confirmed'         # Correct
                    }
                    
                    verification_status = status_map.get(action_code.upper(), 'unconfirmed')
                    condition_data["verificationStatus"] = {
                        "coding": [{
                            "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                            "code": verification_status,
                            "display": verification_status.replace('-', ' ').title()
                        }]
                    }
                    print(f"     Added verificationStatus: {verification_status}")
        except Exception as e:
            print(f"     Error processing verification status {field_id}: {e}")
    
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
