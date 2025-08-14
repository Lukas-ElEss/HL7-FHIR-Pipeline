import os
import csv
import uuid
from typing import Dict, List, Any, Optional
import hl7

from fhir.resources.R4B.servicerequest import ServiceRequest
from fhir.resources.R4B.identifier import Identifier
from fhir.resources.R4B.coding import Coding
from fhir.resources.R4B.codeableconcept import CodeableConcept
from fhir.resources.R4B.reference import Reference

class ORCToServiceRequestHandler:
    """
    Handler für ORC → ServiceRequest-Mapping using CSV-driven approach.
    """
    
    def __init__(self):
        """Initialize handler with ORC-specific CSV mappings."""
        self.mappings = self._load_orc_mappings()
        self.datatype_mappings = {}  # Will be loaded on demand
    
    @classmethod
    def can_handle(cls, segment_name: str, context) -> bool:
        """
        Prüft, ob der Handler für ORC-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context: Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'ORC'
    
    def _load_orc_mappings(self) -> List[Dict]:
        """Load ORC-specific CSV mappings."""
        mappings = []
        base_path = os.path.join(os.path.dirname(__file__), '..', 'mapping_tables/v2-to-fhir/mappings/segments')
        csv_file = os.path.join(base_path, 'HL7 Segment - FHIR R4_ ORC[ServiceRequest] - ORC.csv')
        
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
                        
            print(f"ORCToServiceRequestHandler: Loaded {len(mappings)} ORC mappings")
        except Exception as e:
            print(f"Error loading ORC mappings: {e}")
        
        return mappings
    
    def handle(self, segment: hl7.Segment, context, registry) -> Optional[ServiceRequest]:
        """
        Process ORC segment using CSV-driven mappings to create ServiceRequest resource.
        
        Args:
            segment (hl7.Segment): The ORC segment
            context: Current mapping context
            registry: Mapping registry (not used, handler loads its own mappings)
            
        Returns:
            Optional[ServiceRequest]: Created ServiceRequest FHIR resource
        """
        print(f"   ORCToServiceRequestHandler processing segment with {len(self.mappings)} mappings")
        
        # Initialize ServiceRequest with minimal required fields
        service_request_data = {
            "resourceType": "ServiceRequest",
            "status": "active",
            "intent": "order",
            "subject": {
                "reference": "placeholder-patient"
            },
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
            
            # Extract field number (e.g., "ORC-2" -> 2)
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
                self._process_identifier_field(service_request_data, field_data, field_id, fhir_attribute)
            
            elif 'status' in fhir_attribute:
                self._process_status_field(service_request_data, field_data, field_id)
            
            elif 'priority' in fhir_attribute:
                self._process_priority_field(service_request_data, field_data, field_id)
            
            elif 'requester' in fhir_attribute and 'XCN[Practitioner]' in data_type_mapping:
                self._process_requester_field(service_request_data, field_data, field_id, data_type_mapping, context, registry)
        
                # Create FHIR ServiceRequest resource object
        try:
            service_request = ServiceRequest(**service_request_data)
            service_request.id = context.get_temp_id('ServiceRequest')
            
            print(f"   Created ServiceRequest with {len(service_request.identifier) if service_request.identifier else 0} identifiers")
            if service_request.identifier:
                for ident in service_request.identifier:
                    print(f"     Identifier: {ident.value} (type: {getattr(ident.type, 'text', 'unknown') if ident.type else 'none'})")
            
            context.add_resource('ServiceRequest', service_request)
            return service_request
            
        except Exception as e:
            print(f"   Error creating ServiceRequest resource: {e}")
            return None
    
    def _process_identifier_field(self, service_request_data: Dict, field_data, field_id: str, fhir_attribute: str):
        """Process identifier fields (ORC-2: Placer Order Number, ORC-3: Filler Order Number, etc.)"""
        try:
            # Handle CX datatype: ID^CheckDigit^CheckDigitScheme^AssigningAuthority
            if field_data and len(field_data) > 0:
                identifier_value = str(field_data[0]) if field_data[0] else ''
                
                if identifier_value:
                    # Determine identifier type based on field
                    if field_id == 'ORC-2':  # Placer Order Number
                        identifier = {
                            "value": identifier_value,
                            "type": {
                                "coding": [{
                                    "system": "http://terminology.hl7.org/CodeSystem/v2-0203",
                                    "code": "PLAC",
                                    "display": "Placer Identifier"
                                }]
                            }
                        }
                    elif field_id == 'ORC-3':  # Filler Order Number
                        identifier = {
                            "value": identifier_value,
                            "type": {
                                "coding": [{
                                    "system": "http://terminology.hl7.org/CodeSystem/v2-0203",
                                    "code": "FILL",
                                    "display": "Filler Identifier"
                                }]
                            }
                        }
                    else:
                        identifier = {
                            "value": identifier_value,
                            "system": "http://hospital.local/servicerequest-id"
                        }
                    
                    service_request_data["identifier"].append(identifier)
                    print(f"     Added identifier: {identifier_value} ({field_id})")
        except Exception as e:
            print(f"     Error processing identifier {field_id}: {e}")
    
    def _process_status_field(self, service_request_data: Dict, field_data, field_id: str):
        """Process status field (ORC-1: Order Control)"""
        try:
            if field_data and len(field_data) > 0:
                order_control = str(field_data[0]) if field_data[0] else ''
                if order_control:
                    # Map HL7 order control to FHIR status
                    status_map = {
                        'NW': 'active',      # New order
                        'OK': 'active',      # Order accepted
                        'UA': 'active',      # Unable to accept order
                        'CA': 'revoked',     # Cancel order request
                        'OC': 'completed',   # Order canceled
                        'CR': 'replaced',    # Canceled as requested
                        'UC': 'entered-in-error',  # Unable to cancel
                        'DC': 'revoked',     # Discontinue order request
                        'OD': 'completed',   # Order discontinued
                        'DR': 'replaced',    # Discontinued as requested
                        'UD': 'entered-in-error'   # Unable to discontinue
                    }
                    service_request_data["status"] = status_map.get(order_control.upper(), 'active')
                    print(f"     Added status: {service_request_data['status']} (from {order_control})")
        except Exception as e:
            print(f"     Error processing status {field_id}: {e}")
    
    def _process_priority_field(self, service_request_data: Dict, field_data, field_id: str):
        """Process priority field"""
        try:
            if field_data and len(field_data) > 0:
                priority_code = str(field_data[0]) if field_data[0] else ''
                if priority_code:
                    # Map HL7 priority to FHIR priority
                    priority_map = {
                        'S': 'stat',
                        'A': 'asap',
                        'R': 'routine',
                        'P': 'urgent',
                        'T': 'urgent'
                    }
                    service_request_data["priority"] = priority_map.get(priority_code.upper(), 'routine')
                    print(f"     Added priority: {service_request_data['priority']}")
        except Exception as e:
            print(f"     Error processing priority {field_id}: {e}")
    
    def _process_requester_field(self, service_request_data: Dict, field_data, field_id: str, data_type_mapping: str, context, registry):
        """Process requester field that references practitioners (ORC-12, etc.)"""
        try:
            if 'XCN[Practitioner]' in data_type_mapping and registry:
                # Use CSV-driven datatype processing
                print(f"     Processing {field_id} using {data_type_mapping}")
                practitioner = registry.process_datatype_mapping(data_type_mapping, field_data, context)
                
                if practitioner:
                    service_request_data["requester"] = {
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
                            service_request_data["requester"] = {
                                "reference": f"Practitioner/{practitioner_id}" if practitioner_id else None,
                                "display": practitioner_name if practitioner_name else None
                            }
                            print(f"     Added fallback requester: {practitioner_id or practitioner_name}")
        except Exception as e:
            print(f"     Error processing requester {field_id}: {e}")
