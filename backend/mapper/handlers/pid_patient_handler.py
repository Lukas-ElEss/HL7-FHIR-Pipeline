import os
import csv
import uuid
import hashlib
from typing import Dict, List, Any, Optional, Tuple
import hl7

from fhir.resources.R4B.patient import Patient
from fhir.resources.R4B.humanname import HumanName
from fhir.resources.R4B.identifier import Identifier
from fhir.resources.R4B.address import Address
from fhir.resources.R4B.contactpoint import ContactPoint

class PIDToPatientHandler:
    """
    Handler für PID → Patient-Mapping mit deterministischen IDs und Deduplizierung.
    """
    
    def __init__(self):
        """Initialize handler with PID-specific CSV mappings."""
        self.mappings = self._load_pid_mappings()
        self.datatype_mappings = {}  # Will be loaded on demand
    
    @classmethod
    def can_handle(cls, segment_name: str, context) -> bool:
        """
        Prüft, ob der Handler für PID-Segment zuständig ist.
        
        Args:
            segment_name (str): Name des HL7-Segments
            context: Aktueller Mapping-Kontext
            
        Returns:
            bool: True, wenn der Handler zuständig ist, sonst False
        """
        return segment_name == 'PID'
    
    def _generate_deterministic_id(self, identifier_value: str, assigning_authority: str) -> str:
        """
        Generiert eine deterministische ID basierend auf Identifier und Assigning Authority.
        
        Args:
            identifier_value: Identifier-Wert
            assigning_authority: Assigning Authority
            
        Returns:
            str: Deterministische ID
        """
        # Create a hash from identifier + authority for consistency
        hash_input = f"{assigning_authority}|{identifier_value}".encode('utf-8')
        hash_value = hashlib.sha256(hash_input).hexdigest()[:16]  # Use first 16 chars
        return f"pat-{hash_value}"
    
    def _create_duplicate_detection_criteria(self, patient_data: Dict[str, Any]) -> str:
        """
        Erstellt Kriterien für Duplikat-Erkennung.
        
        Args:
            patient_data: Patient-Daten
            
        Returns:
            str: Suchkriterien für ifNoneExist
        """
        criteria_parts = []
        
        # Primary: Identifier-based detection
        if 'identifier' in patient_data and patient_data['identifier']:
            for identifier in patient_data['identifier']:
                system = identifier.get('system', '')
                value = identifier.get('value', '')
                if system and value:
                    criteria_parts.append(f"identifier={system}|{value}")
        
        # Fallback: Name + birth date + gender
        if not criteria_parts and 'name' in patient_data and patient_data['name']:
            name = patient_data['name'][0]
            family = name.get('family', '')
            given = name.get('given', [])
            given_str = given[0] if given else ''
            
            if family and given_str:
                criteria_parts.append(f"family={family}&given={given_str}")
        
        if 'birthDate' in patient_data and patient_data['birthDate']:
            criteria_parts.append(f"birthdate={patient_data['birthDate']}")
        
        if 'gender' in patient_data and patient_data['gender']:
            criteria_parts.append(f"gender={patient_data['gender']}")
        
        return "&".join(criteria_parts) if criteria_parts else None
    
    def _load_pid_mappings(self) -> List[Dict]:
        """Load PID-specific CSV mappings."""
        mappings = []
        base_path = os.path.join(os.path.dirname(__file__), '..', 'mapping_tables/v2-to-fhir/mappings/segments')
        csv_file = os.path.join(base_path, 'HL7 Segment - FHIR R4_ PID[Patient] - PID.csv')
        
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
                        
            print(f"PIDToPatientHandler: Loaded {len(mappings)} PID mappings")
        except Exception as e:
            print(f"Error loading PID mappings: {e}")
        
        return mappings
    
    def handle(self, segment: hl7.Segment, context, registry) -> Tuple[Optional[Patient], Optional[str], Optional[str]]:
        """
        Process PID segment using CSV-driven mappings to create Patient resource.
        
        Args:
            segment (hl7.Segment): The PID segment
            context: Current mapping context
            registry: Mapping registry (not used, handler loads its own mappings)
            
        Returns:
            Tuple[Optional[Patient], Optional[str], Optional[str]]: 
                - Created Patient FHIR resource
                - Deterministic ID for the patient
                - Duplicate detection criteria
        """
        print(f"   PIDToPatientHandler processing segment with {len(self.mappings)} mappings")
        
        # Initialize Patient with minimal required fields
        patient_data = {
            "resourceType": "Patient",
            "identifier": [],
            "name": [],
            "gender": "unknown"
        }
        
        # Extract key fields for deterministic ID generation
        identifier_value = None
        assigning_authority = None
        
        # Process PID-3 (Patient Identifier List)
        if len(segment) > 3 and segment[3]:
            pid_3 = segment[3]
            if len(pid_3) > 0:
                identifier_value = str(pid_3[0]).strip()
            if len(pid_3) > 3:
                assigning_authority = str(pid_3[3]).strip()
        
        # Generate deterministic ID
        if identifier_value and assigning_authority:
            deterministic_id = self._generate_deterministic_id(identifier_value, assigning_authority)
        else:
            # Fallback to UUID if no identifier available
            deterministic_id = f"pat-{str(uuid.uuid4())[:8]}"
        
        # Set the deterministic ID
        patient_data["id"] = deterministic_id
        
        # Process PID-5 (Patient Name)
        if len(segment) > 5 and segment[5]:
            pid_5 = segment[5]
            if len(pid_5) > 0:
                family_name = str(pid_5[0]).strip()
                if family_name:
                    given_names = []
                    if len(pid_5) > 1:
                        given_names.append(str(pid_5[1]).strip())
                    if len(pid_5) > 2:
                        given_names.append(str(pid_5[2]).strip())
                    
                    patient_data["name"].append({
                        "family": family_name,
                        "given": [name for name in given_names if name]
                    })
        
        # Process PID-7 (Date of Birth)
        if len(segment) > 7 and segment[7]:
            birth_date = str(segment[7]).strip()
            if birth_date and len(birth_date) >= 8:
                # Convert YYYYMMDD to YYYY-MM-DD
                formatted_date = f"{birth_date[0:4]}-{birth_date[4:6]}-{birth_date[6:8]}"
                patient_data["birthDate"] = formatted_date
        
        # Process PID-8 (Sex)
        if len(segment) > 8 and segment[8]:
            sex = str(segment[8]).strip().upper()
            gender_mapping = {
                "M": "male",
                "F": "female",
                "O": "other",
                "U": "unknown"
            }
            patient_data["gender"] = gender_mapping.get(sex, "unknown")
        
        # Process PID-11 (Patient Address)
        if len(segment) > 11 and segment[11]:
            pid_11 = segment[11]
            address = {}
            
            if len(pid_11) > 0:
                street = str(pid_11[0]).strip()
                if street:
                    address["line"] = [street]
            
            if len(pid_11) > 2:
                city = str(pid_11[2]).strip()
                if city:
                    address["city"] = city
            
            if len(pid_11) > 4:
                postal_code = str(pid_11[4]).strip()
                if postal_code:
                    address["postalCode"] = postal_code
            
            if len(pid_11) > 5:
                country = str(pid_11[5]).strip()
                if country:
                    address["country"] = country
            
            if address:
                patient_data["address"] = [address]
        
        # Process PID-13 (Phone Number)
        if len(segment) > 13 and segment[13]:
            phone = str(segment[13]).strip()
            if phone:
                patient_data["telecom"] = [{
                    "system": "phone",
                    "value": phone
                }]
        
        # Add identifier if available
        if identifier_value and assigning_authority:
            patient_data["identifier"].append({
                "system": f"urn:id/{assigning_authority}",
                "value": identifier_value
            })
        
        # Create duplicate detection criteria
        duplicate_criteria = self._create_duplicate_detection_criteria(patient_data)
        
        # Create Patient resource
        try:
            patient = Patient(**patient_data)
            return patient, deterministic_id, duplicate_criteria
        except Exception as e:
            print(f"Error creating Patient resource: {e}")
            return None, deterministic_id, duplicate_criteria
    
    def _process_identifier_field(self, patient_data: Dict, field_data, field_id: str, data_type_mapping: str):
        """Process identifier fields (PID-2, PID-3, PID-4, etc.)"""
        try:
            # Handle CX datatype: ID^CheckDigit^CheckDigitScheme^AssigningAuthority
            if hasattr(field_data, '__len__') and len(field_data) > 0:
                # Get first component (ID value)
                if hasattr(field_data[0], '__len__') and len(field_data[0]) > 0:
                    identifier_value = str(field_data[0][0]) if field_data[0][0] else ''
                    # Get assigning authority if available
                    assigning_authority = str(field_data[0][3]) if len(field_data[0]) > 3 and field_data[0][3] else 'HOSPITAL'
                    
                    if identifier_value:
                        identifier = {
                            "value": identifier_value,
                            "system": f"http://hospital.local/{assigning_authority.lower()}-id"
                        }
                        patient_data["identifier"].append(identifier)
                        print(f"     Added identifier: {identifier_value} (system: {identifier['system']})")
        except Exception as e:
            print(f"     Error processing identifier {field_id}: {e}")
    
    def _process_name_field(self, patient_data: Dict, field_data, field_id: str, data_type_mapping: str):
        """Process name fields (PID-5, PID-9)"""
        try:
            # Handle XPN datatype: FamilyName^GivenName^SecondAndFurtherGivenNames^Suffix^Prefix
            if hasattr(field_data, '__len__') and len(field_data) > 0:
                if hasattr(field_data[0], '__len__') and len(field_data[0]) > 0:
                    family_name = str(field_data[0][0]) if len(field_data[0]) > 0 and field_data[0][0] else ''
                    given_name = str(field_data[0][1]) if len(field_data[0]) > 1 and field_data[0][1] else ''
                    
                    if family_name or given_name:
                        name = {
                            "family": family_name,
                            "given": [given_name] if given_name else []
                        }
                        patient_data["name"].append(name)
                        print(f"     Added name: {family_name}, {given_name}")
        except Exception as e:
            print(f"     Error processing name {field_id}: {e}")
    
    def _process_birth_date_field(self, patient_data: Dict, field_data, field_id: str):
        """Process birth date field (PID-7)"""
        try:
            if field_data and len(field_data) > 0:
                birth_date_str = str(field_data[0]) if field_data[0] else ''
                if birth_date_str and birth_date_str != '1':
                    formatted_date = self._format_date(birth_date_str)
                    if formatted_date:
                        patient_data["birthDate"] = formatted_date
                        print(f"     Added birth date: {formatted_date}")
        except Exception as e:
            print(f"     Error processing birth date {field_id}: {e}")
    
    def _process_gender_field(self, patient_data: Dict, field_data, field_id: str):
        """Process gender field (PID-8)"""
        try:
            if field_data and len(field_data) > 0:
                if hasattr(field_data[0], '__len__') and len(field_data[0]) > 0:
                    gender_code = str(field_data[0][0]) if field_data[0][0] else ''
                    if gender_code:
                        gender_map = {'M': 'male', 'F': 'female', 'D': 'other', 'U': 'unknown'}
                        patient_data["gender"] = gender_map.get(gender_code.upper(), 'unknown')
                        print(f"     Added gender: {patient_data['gender']}")
        except Exception as e:
            print(f"     Error processing gender {field_id}: {e}")
    
    def _process_address_field(self, patient_data: Dict, field_data, field_id: str, data_type_mapping: str):
        """Process address field (PID-11)"""
        try:
            if field_data and len(field_data) > 0:
                address = self._parse_address(field_data[0])
                if address:
                    patient_data["address"] = [address]
                    print(f"     Added address: {address.get('city', 'N/A')}")
        except Exception as e:
            print(f"     Error processing address {field_id}: {e}")
    
    def _process_telecom_field(self, patient_data: Dict, field_data, field_id: str, data_type_mapping: str):
        """Process telecom fields (PID-13, PID-14, PID-40)"""
        try:
            if field_data and len(field_data) > 0:
                phone = str(field_data[0]) if field_data[0] else ''
                if phone:
                    use_map = {'PID-13': 'home', 'PID-14': 'work', 'PID-40': 'mobile'}
                    telecom = {
                        "system": "phone",
                        "value": phone,
                        "use": use_map.get(field_id, 'home')
                    }
                    if "telecom" not in patient_data:
                        patient_data["telecom"] = []
                    patient_data["telecom"].append(telecom)
                    print(f"     Added telecom: {phone} ({telecom['use']})")
        except Exception as e:
            print(f"     Error processing telecom {field_id}: {e}")
    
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
            dict: FHIR-Adressobjekt als Dict oder None
        """
        if not address_components or len(address_components) < 1:
            return None
        
        address_dict = {}
        
        def is_valid_value(value):
            """Check if a value is valid (not None, empty, or just whitespace)"""
            return value and str(value).strip() != ''
        
        if len(address_components) > 0 and is_valid_value(address_components[0]):
            address_dict['line'] = [str(address_components[0]).strip()]
        
        if len(address_components) > 2 and is_valid_value(address_components[2]):
            address_dict['city'] = str(address_components[2]).strip()
        
        if len(address_components) > 3 and is_valid_value(address_components[3]):
            address_dict['state'] = str(address_components[3]).strip()
        
        if len(address_components) > 4 and is_valid_value(address_components[4]):
            address_dict['postalCode'] = str(address_components[4]).strip()
        
        if len(address_components) > 5 and is_valid_value(address_components[5]):
            address_dict['country'] = str(address_components[5]).strip()
        
        return address_dict if address_dict else None
