import os
import csv
import uuid
from typing import Dict, List, Any, Optional
import hl7

from fhir.resources.R4B.coding import Coding
from fhir.resources.R4B.codeableconcept import CodeableConcept
from fhir.resources.R4B.reference import Reference
from fhir.resources.R4B.annotation import Annotation

class OBRToServiceRequestHandler:
    """
    Handler für OBR → ServiceRequest-Mapping using CSV-driven approach.
    """
    
    def __init__(self):
        """Initialize handler with OBR-specific CSV mappings."""
        self.mappings = self._load_obr_mappings()
        self.datatype_mappings = {}  # Will be loaded on demand
    
    def _load_obr_mappings(self) -> List[Dict]:
        """Load OBR-specific CSV mappings."""
        mappings = []
        base_path = os.path.join(os.path.dirname(__file__), '..', 'mapping_tables/v2-to-fhir/mappings/segments')
        csv_file = os.path.join(base_path, 'HL7 Segment - FHIR R4_ OBR[ServiceRequest] - OBR.csv')
        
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
                        
            print(f"OBRToServiceRequestHandler: Loaded {len(mappings)} OBR mappings")
        except Exception as e:
            print(f"Error loading OBR mappings: {e}")
        
        return mappings
    
    @classmethod
    def can_handle(cls, segment_name: str, context) -> bool:
        """
        Prüft, ob der Handler für OBR-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context: Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'OBR'
    
    def handle(self, segment: hl7.Segment, context, registry) -> Optional[Dict]:
        """
        Process OBR segment using CSV-driven mappings to update existing ServiceRequest.
        
        Args:
            segment (hl7.Segment): The OBR segment
            context: Current mapping context
            registry: Mapping registry (not used, handler loads its own mappings)
            
        Returns:
            Optional[Dict]: Updated ServiceRequest or None
        """
        print(f"   OBRToServiceRequestHandler processing segment with {len(self.mappings)} mappings")
        
        # Find existing ServiceRequest to update
        service_requests = context.resource_map.get('ServiceRequest', {})
        if not service_requests:
            print("   No ServiceRequest found to update with OBR info")
            return None
        
        service_request_id = list(service_requests.keys())[0]
        service_request = service_requests[service_request_id]
        
        # Process each CSV mapping
        for mapping in self.mappings:
            field_id = mapping['identifier']
            fhir_attribute = mapping['fhir_attribute']
            data_type_mapping = mapping.get('Data Type Mapping', '')
            
            if not fhir_attribute:
                continue
                
            print(f"   Processing {field_id} -> {fhir_attribute}")
            
            # Extract field number (e.g., "OBR-4" -> 4)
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
            if 'code' in fhir_attribute and field_id == 'OBR-4':
                self._process_code_field(service_request, field_data, field_id)
            
            elif 'authoredOn' in fhir_attribute or 'occurrenceDateTime' in fhir_attribute:
                self._process_datetime_field(service_request, field_data, field_id, fhir_attribute)
            
            elif 'note' in fhir_attribute:
                self._process_note_field(service_request, field_data, field_id)
            
            elif 'reasonCode' in fhir_attribute:
                self._process_reason_field(service_request, field_data, field_id)
            
            elif 'requester' in fhir_attribute and 'XCN[Practitioner]' in data_type_mapping:
                self._process_requester_field(service_request, field_data, field_id, data_type_mapping, context, registry)
        
        print(f"   Updated ServiceRequest with OBR details")
        return service_request
    
    def _process_code_field(self, service_request, field_data, field_id: str):
        """Process code field (OBR-4: Universal Service Identifier)"""
        try:
            if field_data and len(field_data) > 0:
                code_str = str(field_data[0]) if field_data[0] else ''
                if code_str:
                    # Parse CE format: Code^Display^CodeSystem
                    code_parts = code_str.split('^')
                    code = code_parts[0] if len(code_parts) > 0 else ''
                    display = code_parts[1] if len(code_parts) > 1 else ''
                    system = code_parts[2] if len(code_parts) > 2 else 'http://loinc.org'
                    
                    service_request.code = {
                        "coding": [{
                            "code": code,
                            "display": display,
                            "system": system
                        }],
                        "text": display or code
                    }
                    print(f"     Added code: {code} - {display}")
        except Exception as e:
            print(f"     Error processing code {field_id}: {e}")
    
    def _process_datetime_field(self, service_request, field_data, field_id: str, fhir_attribute: str):
        """Process datetime fields (OBR-6: Requested Date/Time, OBR-7: Observation Date/Time)"""
        try:
            if field_data and len(field_data) > 0:
                datetime_str = str(field_data[0]) if field_data[0] else ''
                if datetime_str:
                    formatted_datetime = self._format_datetime(datetime_str)
                    if formatted_datetime:
                        if 'authoredOn' in fhir_attribute:
                            service_request.authoredOn = formatted_datetime
                            print(f"     Added authoredOn: {formatted_datetime}")
                        elif 'occurrenceDateTime' in fhir_attribute:
                            service_request.occurrenceDateTime = formatted_datetime
                            print(f"     Added occurrenceDateTime: {formatted_datetime}")
        except Exception as e:
            print(f"     Error processing datetime {field_id}: {e}")
    
    def _process_note_field(self, service_request, field_data, field_id: str):
        """Process note fields"""
        try:
            if field_data and len(field_data) > 0:
                note_text = str(field_data[0]) if field_data[0] else ''
                if note_text:
                    if not hasattr(service_request, 'note') or not service_request.note:
                        service_request.note = []
                    
                    note = {
                        "text": note_text
                    }
                    service_request.note.append(note)
                    print(f"     Added note: {note_text[:50]}...")
        except Exception as e:
            print(f"     Error processing note {field_id}: {e}")
    
    def _process_reason_field(self, service_request, field_data, field_id: str):
        """Process reason code fields"""
        try:
            if field_data and len(field_data) > 0:
                reason_text = str(field_data[0]) if field_data[0] else ''
                if reason_text:
                    if not hasattr(service_request, 'reasonCode') or not service_request.reasonCode:
                        service_request.reasonCode = []
                    
                    reason_concept = {
                        "text": reason_text
                    }
                    service_request.reasonCode.append(reason_concept)
                    print(f"     Added reasonCode: {reason_text}")
        except Exception as e:
            print(f"     Error processing reason {field_id}: {e}")
    
    def _process_requester_field(self, service_request, field_data, field_id: str, data_type_mapping: str, context, registry):
        """Process requester field that references practitioners (OBR-16, etc.)"""
        try:
            if 'XCN[Practitioner]' in data_type_mapping and registry:
                # Use CSV-driven datatype processing
                print(f"     Processing {field_id} using {data_type_mapping}")
                practitioner = registry.process_datatype_mapping(data_type_mapping, field_data, context)
                
                if practitioner:
                    service_request.requester = {
                        "reference": f"urn:uuid:{practitioner.id}"
                    }
                    print(f"     Added requester: Practitioner/{practitioner.id}")
            else:
                # Fallback processing for XCN fields
                if hasattr(field_data, '__len__') and len(field_data) > 0:
                    if hasattr(field_data[0], '__len__') and len(field_data[0]) > 0:
                        practitioner_id = str(field_data[0][0]) if len(field_data[0]) > 0 and field_data[0][0] else ''
                        practitioner_name = str(field_data[0][1]) if len(field_data[0]) > 1 and field_data[0][1] else ''
                        
                        if practitioner_id or practitioner_name:
                            service_request.requester = {
                                "reference": f"Practitioner/{practitioner_id}" if practitioner_id else None,
                                "display": practitioner_name if practitioner_name else None
                            }
                            print(f"     Added fallback requester: {practitioner_id or practitioner_name}")
        except Exception as e:
            print(f"     Error processing requester {field_id}: {e}")
    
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
