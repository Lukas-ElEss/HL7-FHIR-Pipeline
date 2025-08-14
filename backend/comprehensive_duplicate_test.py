import requests
import json
import os
import sys
from hl7_sim.simulator import OMG_O19_Generator
from copy import deepcopy

API_URL = "http://localhost:5000/api/hl7"

class ComprehensiveDuplicateTest:
    """
    Comprehensive test suite for HL7 to FHIR duplicate detection.
    
    Tests every possible HL7 field change to verify:
    - Crucial field changes (search params) → New resources created
    - Non-crucial field changes → Existing resources updated
    """
    
    def __init__(self):
        self.sim = OMG_O19_Generator()
        self.base_data = None
        self.initial_resource_ids = {}
        self.test_results = []
        
    def send_hl7_message(self, hl7_msg, test_description=""):
        """
        Sends HL7 message to the pipeline and returns response data.
        
        Args:
            hl7_msg (str): HL7 message
            test_description (str): Description of the test
            
        Returns:
            dict: Response data or None on error
        """
        headers = {"Content-Type": "text/plain"}
        response = requests.post(API_URL, data=hl7_msg.encode("utf-8"), headers=headers)
        
        try:
            response_data = response.json()
            return response_data
        except Exception as e:
            print(f"❌ Error parsing response: {e}")
            return None
    
    def display_hl7_message_safely(self, hl7_msg, title="HL7 Message"):
        """
        Displays HL7 message safely in terminal.
        
        Args:
            hl7_msg (str): HL7 message
            title (str): Title for display
        """
        print(f"\n📋 {title}")
        print("─" * 50)
        
        segments = hl7_msg.split('\r')
        for i, segment in enumerate(segments, 1):
            if segment.strip():
                print(f"{i:2d}. {segment}")
    
    def create_initial_message(self):
        """
        Creates and sends the initial message to establish baseline resources.
        
        Returns:
            bool: True if successful, False otherwise
        """
        print("\n" + "="*80)
        print("🚀 CREATING INITIAL MESSAGE - ESTABLISHING BASELINE")
        print("="*80)
        
        # Generate specific data for our test
        self.base_data = self.sim.generate_dummy_data()
        
        # Make patient identifiable
        self.base_data['patient']['id'] = "COMPTEST001"
        self.base_data['patient']['last_name'] = "ComprehensiveTest"
        self.base_data['patient']['first_name'] = "Patient"
        
        # Make operation identifiable
        self.base_data['order']['placer_order_number'] = "OP-2025-COMP-001"
        
        # Make visit identifiable
        self.base_data['visit']['visit_number'] = "VISIT-COMP-001"
        
        # Make diagnosis identifiable
        self.base_data['procedure']['diagnosis_code'] = "Z51.1"
        self.base_data['procedure']['diagnosis_text'] = "Chemotherapy session"
        
        # Create and send initial message
        initial_msg = self.sim.create_omg_o19_message(self.base_data)
        
        print("📋 INITIAL MESSAGE:")
        self.display_hl7_message_safely(initial_msg, "INITIAL MESSAGE")
        
        print("\n🚀 Sending initial message...")
        response = self.send_hl7_message(initial_msg, "INITIAL MESSAGE")
        
        if response and 'resource_ids' in response:
            self.initial_resource_ids = response['resource_ids']
            print(f"\n✅ INITIAL RESOURCES CREATED:")
            for resource_type, resource_ids in self.initial_resource_ids.items():
                print(f"   {resource_type}: {resource_ids}")
            return True
        else:
            print("❌ Failed to create initial resources")
            return False
    
    def define_field_tests(self):
        """
        Defines all the field tests to run.
        
        Returns:
            list: List of test definitions
        """
        return [
            # =================================================================
            # PATIENT (PID) FIELD TESTS
            # =================================================================
            {
                "category": "Patient (PID)",
                "field": "PID-3 (Patient ID)",
                "description": "Change patient ID - CRUCIAL (search param)",
                "segment": "PID",
                "field_index": 3,
                "new_value": "COMPTEST002",
                "expected_behavior": "CREATE_NEW",
                "reason": "Patient ID is search parameter for duplicate detection"
            },
            {
                "category": "Patient (PID)",
                "field": "PID-5 (Patient Name)",
                "description": "Change patient last name - NON-CRUCIAL",
                "segment": "PID",
                "field_index": 5,
                "new_value": "ModifiedName",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Patient name is not used in search parameters"
            },
            {
                "category": "Patient (PID)",
                "field": "PID-6 (Mother's Maiden Name)",
                "description": "Change mother's maiden name - NON-CRUCIAL",
                "segment": "PID",
                "field_index": 6,
                "new_value": "NewMaidenName",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Mother's maiden name is not used in search parameters"
            },
            {
                "category": "Patient (PID)",
                "field": "PID-7 (Date of Birth)",
                "description": "Change date of birth - NON-CRUCIAL",
                "segment": "PID",
                "field_index": 7,
                "new_value": "19800101",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Date of birth is not used in search parameters"
            },
            {
                "category": "Patient (PID)",
                "field": "PID-8 (Gender)",
                "description": "Change gender - NON-CRUCIAL",
                "segment": "PID",
                "field_index": 8,
                "new_value": "M",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Gender is not used in search parameters"
            },
            {
                "category": "Patient (PID)",
                "field": "PID-11 (Address)",
                "description": "Change patient address - NON-CRUCIAL",
                "segment": "PID",
                "field_index": 11,
                "new_value": "NewAddress 123^^NewCity^^12345^DE",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Address is not used in search parameters"
            },
            {
                "category": "Patient (PID)",
                "field": "PID-13 (Phone)",
                "description": "Change phone number - NON-CRUCIAL",
                "segment": "PID",
                "field_index": 13,
                "new_value": "0123456789",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Phone number is not used in search parameters"
            },
            
            # =================================================================
            # ENCOUNTER (PV1) FIELD TESTS
            # =================================================================
            {
                "category": "Encounter (PV1)",
                "field": "PV1-19 (Visit Number)",
                "description": "Change visit number - CRUCIAL (search param)",
                "segment": "PV1",
                "field_index": 19,
                "new_value": "VISIT-COMP-002",
                "expected_behavior": "CREATE_NEW",
                "reason": "Visit number is search parameter for Encounter duplicate detection"
            },
            {
                "category": "Encounter (PV1)",
                "field": "PV1-2 (Patient Class)",
                "description": "Change patient class - NON-CRUCIAL",
                "segment": "PV1",
                "field_index": 2,
                "new_value": "O",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Patient class is not used in search parameters"
            },
            {
                "category": "Encounter (PV1)",
                "field": "PV1-7 (Attending Physician)",
                "description": "Change attending physician - NON-CRUCIAL",
                "segment": "PV1",
                "field_index": 7,
                "new_value": "9999^NewDoctor^Name",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Attending physician is not used in search parameters"
            },
            {
                "category": "Encounter (PV1)",
                "field": "PV1-44 (Admit Date/Time)",
                "description": "Change admit date/time - NON-CRUCIAL",
                "segment": "PV1",
                "field_index": 44,
                "new_value": "202508130900",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Admit date/time is not used in search parameters"
            },
            
            # =================================================================
            # SERVICE REQUEST (ORC) FIELD TESTS
            # =================================================================
            {
                "category": "ServiceRequest (ORC)",
                "field": "ORC-2 (Placer Order Number)",
                "description": "Change placer order number - CRUCIAL (search param)",
                "segment": "ORC",
                "field_index": 2,
                "new_value": "OP-2025-COMP-002",
                "expected_behavior": "CREATE_NEW",
                "reason": "Placer order number is search parameter for ServiceRequest duplicate detection"
            },
            {
                "category": "ServiceRequest (ORC)",
                "field": "ORC-1 (Order Control)",
                "description": "Change order control - NON-CRUCIAL",
                "segment": "ORC",
                "field_index": 1,
                "new_value": "CA",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Order control is not used in search parameters"
            },
            {
                "category": "ServiceRequest (ORC)",
                "field": "ORC-12 (Ordering Provider)",
                "description": "Change ordering provider - NON-CRUCIAL",
                "segment": "ORC",
                "field_index": 12,
                "new_value": "8888^NewProvider^Name",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Ordering provider is not used in search parameters"
            },
            {
                "category": "ServiceRequest (ORC)",
                "field": "ORC-9 (Transaction Date/Time)",
                "description": "Change transaction date/time - NON-CRUCIAL",
                "segment": "ORC",
                "field_index": 9,
                "new_value": "202508130900",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Transaction date/time is not used in search parameters"
            },
            
            # =================================================================
            # PROCEDURE (OBR) FIELD TESTS
            # =================================================================
            {
                "category": "Procedure (OBR)",
                "field": "OBR-4 (Universal Service ID)",
                "description": "Change procedure code - NON-CRUCIAL",
                "segment": "OBR",
                "field_index": 4,
                "new_value": "2-123^NewProcedure^OPS",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Procedure code is not used in search parameters"
            },
            {
                "category": "Procedure (OBR)",
                "field": "OBR-13 (Relevant Clinical Information)",
                "description": "Change clinical information - NON-CRUCIAL",
                "segment": "OBR",
                "field_index": 13,
                "new_value": "20250813090000",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Clinical information is not used in search parameters"
            },
            {
                "category": "Procedure (OBR)",
                "field": "OBR-16 (Ordering Provider)",
                "description": "Change ordering provider - NON-CRUCIAL",
                "segment": "OBR",
                "field_index": 16,
                "new_value": "7777^NewOrderingProvider^Name",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Ordering provider is not used in search parameters"
            },
            
            # =================================================================
            # TIMING (TQ1) FIELD TESTS
            # =================================================================
            {
                "category": "Timing (TQ1)",
                "field": "TQ1-4 (Start Date/Time)",
                "description": "Change start date/time - NON-CRUCIAL",
                "segment": "TQ1",
                "field_index": 4,
                "new_value": "202508140900",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Start date/time is not used in search parameters"
            },
            {
                "category": "Timing (TQ1)",
                "field": "TQ1-5 (End Date/Time)",
                "description": "Change end date/time - NON-CRUCIAL",
                "segment": "TQ1",
                "field_index": 5,
                "new_value": "202508141100",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "End date/time is not used in search parameters"
            },
            
            # =================================================================
            # DIAGNOSIS (DG1) FIELD TESTS
            # =================================================================
            {
                "category": "Diagnosis (DG1)",
                "field": "DG1-3 (Diagnosis Code)",
                "description": "Change diagnosis code - CRUCIAL (search param)",
                "segment": "DG1",
                "field_index": 3,
                "new_value": "Z51.2^NewDiagnosis^ICD-10-GM",
                "expected_behavior": "CREATE_NEW",
                "reason": "Diagnosis code is search parameter for Condition duplicate detection"
            },
            {
                "category": "Diagnosis (DG1)",
                "field": "DG1-5 (Diagnosis Date/Time)",
                "description": "Change diagnosis date/time - NON-CRUCIAL",
                "segment": "DG1",
                "field_index": 5,
                "new_value": "202508130900",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Diagnosis date/time is not used in search parameters"
            },
            {
                "category": "Diagnosis (DG1)",
                "field": "DG1-16 (Diagnosing Clinician)",
                "description": "Change diagnosing clinician - NON-CRUCIAL",
                "segment": "DG1",
                "field_index": 16,
                "new_value": "6666^NewClinician^Name",
                "expected_behavior": "UPDATE_EXISTING",
                "reason": "Diagnosing clinician is not used in search parameters"
            }
        ]
    
    def modify_hl7_field(self, hl7_msg, segment_name, field_index, new_value):
        """
        Modifies a specific field in an HL7 message.
        
        Args:
            hl7_msg (str): Original HL7 message
            segment_name (str): Name of the segment to modify
            field_index (int): Field index to modify (1-based)
            new_value (str): New value for the field
            
        Returns:
            str: Modified HL7 message
        """
        segments = hl7_msg.split('\r')
        modified_segments = []
        
        for segment in segments:
            if segment.startswith(segment_name):
                # Split segment into fields
                fields = segment.split('|')
                
                # Ensure field index exists
                while len(fields) <= field_index:
                    fields.append('')
                
                # Modify the specified field
                fields[field_index] = new_value
                
                # Reconstruct segment
                modified_segment = '|'.join(fields)
                modified_segments.append(modified_segment)
            else:
                modified_segments.append(segment)
        
        return '\r'.join(modified_segments)
    
    def analyze_test_result(self, test_def, initial_ids, current_ids):
        """
        Analyzes the test result to determine if duplicate detection worked correctly.
        
        Args:
            test_def (dict): Test definition
            initial_ids (dict): Initial resource IDs
            current_ids (dict): Current resource IDs after test
            
        Returns:
            dict: Analysis result
        """
        result = {
            "test": test_def,
            "passed": False,
            "analysis": {},
            "issues": []
        }
        
        # Analyze each resource type
        for resource_type in ['Patient', 'ServiceRequest', 'Encounter', 'Condition']:
            if resource_type in initial_ids and resource_type in current_ids:
                initial_id = initial_ids[resource_type][0] if initial_ids[resource_type] else None
                current_id = current_ids[resource_type][0] if current_ids[resource_type] else None
                
                if test_def["expected_behavior"] == "CREATE_NEW":
                    # Should create new resource (different ID)
                    if initial_id != current_id:
                        result["analysis"][resource_type] = {
                            "status": "✅ PASSED",
                            "behavior": "Created new resource as expected",
                            "initial_id": initial_id,
                            "current_id": current_id
                        }
                    else:
                        result["analysis"][resource_type] = {
                            "status": "❌ FAILED",
                            "behavior": "Should have created new resource but got same ID",
                            "initial_id": initial_id,
                            "current_id": current_id
                        }
                        result["issues"].append(f"{resource_type}: Expected new resource but got same ID")
                
                elif test_def["expected_behavior"] == "UPDATE_EXISTING":
                    # Should update existing resource (same ID)
                    if initial_id == current_id:
                        result["analysis"][resource_type] = {
                            "status": "✅ PASSED",
                            "behavior": "Updated existing resource as expected",
                            "resource_id": current_id
                        }
                    else:
                        result["analysis"][resource_type] = {
                            "status": "❌ FAILED",
                            "behavior": "Should have updated existing resource but got new ID",
                            "initial_id": initial_id,
                            "current_id": current_id
                        }
                        result["issues"].append(f"{resource_type}: Expected update but got new resource")
        
        # Determine overall test result
        result["passed"] = len(result["issues"]) == 0
        
        return result
    
    def run_comprehensive_test(self):
        """
        Runs the comprehensive duplicate detection test suite.
        """
        print("🏥 HL7-FHIR Pipeline - Comprehensive Duplicate Detection Test")
        print("="*80)
        print("Testing every HL7 field change to verify duplicate detection logic")
        print("="*80)
        
        # Step 1: Create initial message
        if not self.create_initial_message():
            print("❌ Cannot proceed without initial resources")
            return
        
        # Step 2: Get field tests
        field_tests = self.define_field_tests()
        
        print(f"\n📋 Running {len(field_tests)} field tests...")
        print("="*80)
        
        # Step 3: Run each test
        for i, test_def in enumerate(field_tests, 1):
            print(f"\n🧪 TEST {i}/{len(field_tests)}: {test_def['field']}")
            print("─" * 60)
            print(f"Category: {test_def['category']}")
            print(f"Description: {test_def['description']}")
            print(f"Expected Behavior: {test_def['expected_behavior']}")
            print(f"Reason: {test_def['reason']}")
            
            # Create modified message
            modified_data = deepcopy(self.base_data)
            modified_msg = self.sim.create_omg_o19_message(modified_data)
            
            # Modify the specific field
            modified_msg = self.modify_hl7_field(
                modified_msg, 
                test_def['segment'], 
                test_def['field_index'], 
                test_def['new_value']
            )
            
            print(f"\n📝 Modified field: {test_def['field']} = {test_def['new_value']}")
            
            # Send modified message
            print("🚀 Sending modified message...")
            response = self.send_hl7_message(modified_msg, f"TEST {i}: {test_def['field']}")
            
            if response and 'resource_ids' in response:
                current_ids = response['resource_ids']
                
                # Analyze result
                test_result = self.analyze_test_result(test_def, self.initial_resource_ids, current_ids)
                
                # Display result
                print(f"\n📊 TEST RESULT: {'✅ PASSED' if test_result['passed'] else '❌ FAILED'}")
                
                for resource_type, analysis in test_result["analysis"].items():
                    print(f"\n   {resource_type}:")
                    print(f"     Status: {analysis['status']}")
                    print(f"     Behavior: {analysis['behavior']}")
                    if 'resource_id' in analysis:
                        print(f"     Resource ID: {analysis['resource_id']}")
                    else:
                        print(f"     Initial ID: {analysis['initial_id']}")
                        print(f"     Current ID: {analysis['current_id']}")
                
                if test_result["issues"]:
                    print(f"\n   ⚠️  Issues:")
                    for issue in test_result["issues"]:
                        print(f"     - {issue}")
                
                # Store result
                self.test_results.append(test_result)
                
                # Update initial IDs for next test (so we can test cascading effects)
                self.initial_resource_ids = current_ids
                
            else:
                print("❌ Failed to get response from pipeline")
                test_result = {
                    "test": test_def,
                    "passed": False,
                    "analysis": {},
                    "issues": ["Failed to get response from pipeline"]
                }
                self.test_results.append(test_result)
        
        # Step 4: Generate summary report
        self.generate_summary_report()
    
    def generate_summary_report(self):
        """
        Generates a comprehensive summary report of all test results.
        """
        print("\n" + "="*80)
        print("📊 COMPREHENSIVE TEST SUMMARY REPORT")
        print("="*80)
        
        total_tests = len(self.test_results)
        passed_tests = sum(1 for result in self.test_results if result["passed"])
        failed_tests = total_tests - passed_tests
        
        print(f"Total Tests: {total_tests}")
        print(f"✅ Passed: {passed_tests}")
        print(f"❌ Failed: {failed_tests}")
        print(f"Success Rate: {(passed_tests/total_tests)*100:.1f}%")
        
        if failed_tests > 0:
            print(f"\n❌ FAILED TESTS:")
            for i, result in enumerate(self.test_results, 1):
                if not result["passed"]:
                    print(f"   {i}. {result['test']['field']}: {result['test']['description']}")
                    for issue in result["issues"]:
                        print(f"      - {issue}")
        
        print(f"\n🎯 RECOMMENDATIONS:")
        if failed_tests == 0:
            print("   🎉 All tests passed! Duplicate detection is working perfectly.")
        else:
            print(f"   🔧 {failed_tests} tests failed. Review the issues above and fix the duplicate detection logic.")
            print("   💡 Focus on fixing search parameter handling for failed resource types.")
        
        print("="*80)

if __name__ == "__main__":
    test_suite = ComprehensiveDuplicateTest()
    test_suite.run_comprehensive_test()
