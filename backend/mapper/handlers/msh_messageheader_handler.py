import os
import csv
import uuid
from typing import Dict, List, Any, Optional
import hl7

from fhir.resources.R4B.messageheader import MessageHeader, MessageHeaderSource, MessageHeaderDestination
from fhir.resources.R4B.coding import Coding

class MSHToMessageHeaderHandler:
    """
    Handler für MSH → MessageHeader-Mapping using CSV-driven approach.
    """
    
    def __init__(self):
        """Initialize handler with MSH-specific CSV mappings."""
        self.mappings = self._load_msh_mappings()
        self.datatype_mappings = {}  # Will be loaded on demand
    
    @classmethod
    def can_handle(cls, segment_name: str, context) -> bool:
        """
        Prüft, ob der Handler für MSH-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context: Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'MSH'
    
    def _load_msh_mappings(self) -> List[Dict]:
        """Load MSH-specific CSV mappings."""
        mappings = []
        base_path = os.path.join(os.path.dirname(__file__), '..', 'mapping_tables/v2-to-fhir/mappings/segments')
        csv_file = os.path.join(base_path, 'HL7 Segment - FHIR R4_ MSH[MessageHeader] - R4.csv')
        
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
                        
            print(f"MSHToMessageHeaderHandler: Loaded {len(mappings)} MSH mappings")
        except Exception as e:
            print(f"Error loading MSH mappings: {e}")
        
        return mappings
    
    def handle(self, segment: hl7.Segment, context, registry) -> Optional[MessageHeader]:
        """
        Process MSH segment using CSV-driven mappings to create MessageHeader resource.
        
        Args:
            segment (hl7.Segment): The MSH segment
            context: Current mapping context
            registry: Mapping registry (not used, handler loads its own mappings)
            
        Returns:
            Optional[MessageHeader]: Created MessageHeader FHIR resource
        """
        print(f"   MSHToMessageHeaderHandler processing segment with {len(self.mappings)} mappings")
        
        # Initialize MessageHeader with minimal required fields
        message_header_data = {
            "resourceType": "MessageHeader",
            "eventCoding": {
                "system": "http://terminology.hl7.org/CodeSystem/v2-0003",
                "code": "OMG",
                "display": "Surgical Order"
            },
            "source": {
                "name": "TestMedico",
                "endpoint": "urn:system:HOSPITAL"
            },
            "focus": []
        }
        
        # Process each CSV mapping
        for mapping in self.mappings:
            field_id = mapping['identifier']
            fhir_attribute = mapping['fhir_attribute']
            data_type_mapping = mapping.get('Data Type Mapping', '')
            
            if not fhir_attribute:
                continue
                
            print(f"   Processing {field_id} -> {fhir_attribute}")
            
            # Extract field number (e.g., "MSH-10" -> 10)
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
            
            # Process based on FHIR attribute and field
            if field_id == 'MSH-3' and 'source.name' in fhir_attribute:
                message_header_data["source"]["name"] = str(field_data[0])
                print(f"     Set source.name: {field_data[0]}")
                
            elif field_id == 'MSH-4' and 'source.endpoint' in fhir_attribute:
                message_header_data["source"]["endpoint"] = str(field_data[0])
                print(f"     Set source.endpoint: {field_data[0]}")
                
            elif field_id == 'MSH-5' and 'destination' in fhir_attribute:
                if "destination" not in message_header_data:
                    message_header_data["destination"] = []
                message_header_data["destination"].append({
                    "name": str(field_data[0]),
                    "endpoint": "urn:system:PMS"
                })
                print(f"     Set destination.name: {field_data[0]}")
                
            elif field_id == 'MSH-6' and 'destination' in fhir_attribute:
                if "destination" not in message_header_data:
                    message_header_data["destination"] = [{"name": "FHIR Mapper"}]
                if len(message_header_data["destination"]) > 0:
                    message_header_data["destination"][0]["endpoint"] = str(field_data[0])
                print(f"     Set destination.endpoint: {field_data[0]}")
                
            elif field_id == 'MSH-7' and 'timestamp' in fhir_attribute:
                formatted_datetime = self._format_datetime(str(field_data[0]))
                if formatted_datetime:
                    message_header_data["timestamp"] = formatted_datetime
                    print(f"     Set timestamp: {formatted_datetime}")
                    
            elif field_id == 'MSH-9' and 'eventCoding' in fhir_attribute:
                # MSH-9 contains message type info - update eventCoding if needed
                if hasattr(field_data[0], '__len__') and len(field_data[0]) > 0:
                    event_type = str(field_data[0][0]) if field_data[0][0] else 'OMG'
                    message_header_data["eventCoding"]["code"] = event_type
                    print(f"     Set eventCoding.code: {event_type}")
                    
            elif field_id == 'MSH-10':
                # Message control ID
                control_id = str(field_data[0]) if field_data[0] else ''
                if control_id:
                    import re
                    sanitized_id = re.sub(r'[^A-Za-z0-9\-\.]', '-', control_id)
                    message_header_data["id"] = sanitized_id
                    print(f"     Set id: {sanitized_id}")
        
        # Set default ID if not set from MSH-10
        if "id" not in message_header_data:
            message_header_data["id"] = context.get_temp_id('MessageHeader')
        
        # Create FHIR MessageHeader resource object
        try:
            message_header = MessageHeader(**message_header_data)
            
            print(f"   Created MessageHeader with source: {message_header.source.name}")
            
            context.add_resource('MessageHeader', message_header)
            return message_header
            
        except Exception as e:
            print(f"   Error creating MessageHeader resource: {e}")
            return None
    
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
