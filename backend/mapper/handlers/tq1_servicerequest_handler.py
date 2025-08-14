import os
import uuid
from typing import Dict, List, Any, Optional
import hl7

from fhir.resources.R4B.timing import Timing, TimingRepeat
from fhir.resources.R4B.period import Period
from fhir.resources.R4B.annotation import Annotation

class TQ1ToServiceRequestHandler:
    """
    Handler für TQ1 → ServiceRequest-Mapping (Zeitplanungsinfo) using CSV-driven approach.
    """
    
    def __init__(self):
        """Initialize handler with TQ1-specific CSV mappings."""
        self.mappings = self._load_tq1_mappings()
        self.datatype_mappings = {}  # Will be loaded on demand
    
    def _load_tq1_mappings(self) -> list:
        """Load TQ1-specific CSV mappings."""
        import csv
        mappings = []
        base_path = os.path.join(os.path.dirname(__file__), '..', 'mapping_tables/v2-to-fhir/mappings/segments')
        csv_file = os.path.join(base_path, 'HL7 Segment - FHIR R4_ TQ1[ServiceRequest] - TQ1.csv')
        
        try:
            with open(csv_file, 'r', encoding='utf-8') as csvfile:
                lines = csvfile.readlines()
                header_row_index = 0
                for i, line in enumerate(lines):
                    if 'Identifier' in line and 'FHIR Attribute' in line:
                        header_row_index = i
                        break
                csvfile.seek(0)
                for i in range(header_row_index):
                    next(csvfile)
                reader = csv.DictReader(csvfile)
                for row in reader:
                    identifier = row.get('identifier') or row.get('Identifier')
                    fhir_attribute = row.get('fhir_attribute') or row.get('FHIR Attribute')
                    if identifier and fhir_attribute:
                        normalized_row = dict(row)
                        normalized_row['identifier'] = identifier
                        normalized_row['fhir_attribute'] = fhir_attribute
                        mappings.append(normalized_row)
            print(f"TQ1ToServiceRequestHandler: Loaded {len(mappings)} TQ1 mappings")
        except Exception as e:
            print(f"Error loading TQ1 mappings: {e}")
        return mappings
    
    @classmethod
    def can_handle(cls, segment_name: str, context) -> bool:
        """
        Prüft, ob der Handler für TQ1-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context: Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'TQ1'
    
    def handle(self, segment: hl7.Segment, context, registry) -> Optional[Dict]:
        """
        Process TQ1 segment using CSV-driven mappings to update ServiceRequest with timing info.
        
        Args:
            segment (hl7.Segment): The TQ1 segment
            context: Current mapping context
            registry: Mapping registry (not used, handler loads its own mappings)
            
        Returns:
            Optional[Dict]: Updated ServiceRequest or None
        """
        print(f"   TQ1ToServiceRequestHandler processing segment with {len(self.mappings)} mappings")
        
        service_requests = context.resource_map.get('ServiceRequest', {})
        if not service_requests:
            print("   No ServiceRequest found to update with TQ1 timing info")
            return None
        
        service_request_id = list(service_requests.keys())[0]
        service_request = service_requests[service_request_id]
        
        for mapping in self.mappings:
            if not mapping['fhir_attribute']:
                continue
            
            field_id = mapping['identifier']
            fhir_attr = mapping['fhir_attribute']
            
            if field_id == 'TQ1-4':
                if len(segment) > 4 and segment[4][0]:
                    start_datetime = self._format_datetime(segment[4][0])
                    if start_datetime:
                        if not hasattr(service_request, 'occurrenceTiming') or not service_request.occurrenceTiming:
                            repeat = TimingRepeat()
                            service_request.occurrenceTiming = Timing(repeat=repeat)
                        elif not hasattr(service_request.occurrenceTiming, 'repeat') or not service_request.occurrenceTiming.repeat:
                            service_request.occurrenceTiming.repeat = TimingRepeat()
                        
                        if not hasattr(service_request.occurrenceTiming.repeat, 'boundsPeriod') or not service_request.occurrenceTiming.repeat.boundsPeriod:
                            service_request.occurrenceTiming.repeat.boundsPeriod = Period()
                        service_request.occurrenceTiming.repeat.boundsPeriod.start = start_datetime
            
            elif field_id == 'TQ1-5':
                if len(segment) > 5 and segment[5][0]:
                    end_datetime = self._format_datetime(segment[5][0])
                    if end_datetime:
                        if not hasattr(service_request, 'occurrenceTiming') or not service_request.occurrenceTiming:
                            repeat = TimingRepeat()
                            service_request.occurrenceTiming = Timing(repeat=repeat)
                        elif not hasattr(service_request.occurrenceTiming, 'repeat') or not service_request.occurrenceTiming.repeat:
                            service_request.occurrenceTiming.repeat = TimingRepeat()
                        
                        if not hasattr(service_request.occurrenceTiming.repeat, 'boundsPeriod') or not service_request.occurrenceTiming.repeat.boundsPeriod:
                            service_request.occurrenceTiming.repeat.boundsPeriod = Period()
                        service_request.occurrenceTiming.repeat.boundsPeriod.end = end_datetime
            
            elif field_id == 'TQ1-6':
                if len(segment) > 6 and segment[6][0]:
                    duration = self._parse_duration(segment[6][0])
                    if duration:
                        if not hasattr(service_request, 'occurrenceTiming') or not service_request.occurrenceTiming:
                            repeat = TimingRepeat()
                            service_request.occurrenceTiming = Timing(repeat=repeat)
                        elif not hasattr(service_request.occurrenceTiming, 'repeat') or not service_request.occurrenceTiming.repeat:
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
                        note = Annotation(text=instruction_text)
                        service_request.note.append(note)
        
        return service_request
    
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
