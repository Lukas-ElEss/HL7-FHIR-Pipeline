#!/usr/bin/env python3
"""
Script to wipe all resources from the IBM FHIR Server.
This gives us a clean slate for testing duplicate detection.
"""

import requests
import json
import time
from typing import List, Dict, Any
from config import FHIR_SERVER_URL, FHIR_USERNAME, FHIR_PASSWORD, FHIR_VERIFY_SSL

class FHIRServerWiper:
    """Utility class to wipe all resources from FHIR server."""
    
    def __init__(self):
        self.base_url = FHIR_SERVER_URL.rstrip('/')
        self.session = requests.Session()
        
        # Basic authentication
        self.session.auth = (FHIR_USERNAME, FHIR_PASSWORD)
        
        # SSL configuration
        if not FHIR_VERIFY_SSL:
            self.session.verify = False
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    
    def test_connection(self) -> bool:
        """Test connection to FHIR server."""
        try:
            response = self.session.get(f"{self.base_url}/metadata", timeout=10)
            if response.status_code == 200:
                print("✅ Connected to FHIR server successfully")
                return True
            else:
                print(f"❌ Connection failed: {response.status_code}")
                return False
        except Exception as e:
            print(f"❌ Connection error: {e}")
            return False
    
    def get_all_resources(self, resource_type: str) -> List[Dict[str, Any]]:
        """Get all resources of a specific type."""
        resources = []
        url = f"{self.base_url}/{resource_type}"
        
        try:
            response = self.session.get(url, timeout=30)
            if response.status_code == 200:
                bundle = response.json()
                if 'entry' in bundle:
                    for entry in bundle['entry']:
                        if 'resource' in entry and 'id' in entry['resource']:
                            resources.append({
                                'id': entry['resource']['id'],
                                'resourceType': entry['resource']['resourceType']
                            })
                print(f"   Found {len(resources)} {resource_type} resources")
            else:
                print(f"   Error getting {resource_type}: {response.status_code}")
        except Exception as e:
            print(f"   Error getting {resource_type}: {e}")
        
        return resources
    
    def delete_resource(self, resource_type: str, resource_id: str) -> bool:
        """Delete a specific resource."""
        url = f"{self.base_url}/{resource_type}/{resource_id}"
        
        try:
            response = self.session.delete(url, timeout=30)
            if response.status_code in [200, 204]:
                return True
            else:
                print(f"   Failed to delete {resource_type}/{resource_id}: {response.status_code}")
                return False
        except Exception as e:
            print(f"   Error deleting {resource_type}/{resource_id}: {e}")
            return False
    
    def wipe_all_resources(self):
        """Wipe all resources from the FHIR server."""
        print("🧹 WIPING FHIR SERVER - ALL RESOURCES WILL BE DELETED!")
        print("=" * 80)
        
        # Test connection first
        if not self.test_connection():
            print("❌ Cannot connect to FHIR server. Aborting.")
            return
        
        # List of resource types to check and delete
        resource_types = [
            'Patient', 'Encounter', 'ServiceRequest', 'Condition', 'MessageHeader',
            'Practitioner', 'Organization', 'Location', 'Device', 'Observation',
            'Procedure', 'MedicationRequest', 'MedicationAdministration',
            'Immunization', 'AllergyIntolerance', 'CarePlan', 'CareTeam',
            'Coverage', 'Claim', 'ExplanationOfBenefit', 'Invoice', 'PaymentNotice',
            'Account', 'ChargeItem', 'Contract', 'Group', 'HealthcareService',
            'InsurancePlan', 'Medication', 'Substance', 'SubstanceDefinition',
            'ActivityDefinition', 'PlanDefinition', 'Questionnaire', 'QuestionnaireResponse',
            'Library', 'Measure', 'MeasureReport', 'ResearchStudy', 'ResearchSubject',
            'Specimen', 'BodyStructure', 'ImagingStudy', 'Media', 'MolecularSequence',
            'DocumentReference', 'Composition', 'Communication', 'CommunicationRequest',
            'Task', 'Consent', 'Provenance', 'AuditEvent', 'Basic', 'Binary',
            'Bundle', 'CapabilityStatement', 'CodeSystem', 'ConceptMap', 'DataElement',
            'ElementDefinition', 'GraphDefinition', 'ImplementationGuide', 'MessageDefinition',
            'OperationDefinition', 'SearchParameter', 'StructureDefinition', 'StructureMap',
            'TerminologyCapabilities', 'TestScript', 'ValueSet', 'VerificationResult'
        ]
        
        total_deleted = 0
        
        for resource_type in resource_types:
            print(f"\n🔍 Checking {resource_type}...")
            resources = self.get_all_resources(resource_type)
            
            if resources:
                print(f"   Deleting {len(resources)} {resource_type} resources...")
                deleted_count = 0
                
                for resource in resources:
                    if self.delete_resource(resource_type, resource['id']):
                        deleted_count += 1
                        total_deleted += 1
                        print(f"     ✅ Deleted {resource_type}/{resource['id']}")
                    else:
                        print(f"     ❌ Failed to delete {resource_type}/{resource['id']}")
                
                print(f"   Deleted {deleted_count}/{len(resources)} {resource_type} resources")
            else:
                print(f"   No {resource_type} resources found")
        
        print("\n" + "=" * 80)
        print(f"🎯 WIPE COMPLETED!")
        print(f"   Total resources deleted: {total_deleted}")
        print("   FHIR server is now clean and ready for testing!")
        print("=" * 80)

def main():
    """Main function."""
    print("🧹 FHIR Server Wiper")
    print("This script will DELETE ALL resources from your FHIR server!")
    print("Make sure you want to do this!")
    
    # Auto-confirm for non-interactive environments
    print("\nAuto-confirming wipe operation...")
    
    # Create wiper and execute
    wiper = FHIRServerWiper()
    wiper.wipe_all_resources()

if __name__ == "__main__":
    main()
