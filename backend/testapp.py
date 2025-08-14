import requests
import json
import os
import sys
from hl7_sim.simulator import OMG_O19_Generator

API_URL = "http://localhost:5000/api/hl7"

def send_hl7_message(hl7_msg, message_description=""):
    """
    Sends HL7 message to the pipeline and displays results.
    
    Args:
        hl7_msg (str): HL7 message
        message_description (str): Description of the message
        
    Returns:
        dict: Response data or None on error
    """
    if message_description:
        print(f"\n{'='*70}")
        print(f"SENDING: {message_description}")
        print(f"{'='*70}")
    
    headers = {"Content-Type": "text/plain"}
    response = requests.post(API_URL, data=hl7_msg.encode("utf-8"), headers=headers)
    print(f"Status: {response.status_code}")
    
    try:
        response_data = response.json()
        
        # DEBUG: Show complete response structure
        print(f"\n🔍 RESPONSE STRUCTURE DEBUG:")
        print(f"   Response keys: {list(response_data.keys())}")
        print(f"   Status: {response_data.get('status', 'NOT SET')}")
        print(f"   Message: {response_data.get('message', 'NOT SET')}")
        print(f"   FHIR Resources: {response_data.get('fhir_resources', 'NOT SET')}")
        
        # Check for resource_ids in different possible locations
        resource_ids = None
        if 'resource_ids' in response_data:
            resource_ids = response_data['resource_ids']
            print(f"   Resource IDs found: {resource_ids}")
        elif 'created_resources' in response_data:
            print(f"   Created Resources: {response_data['created_resources']}")
        else:
            print(f"   No resource_ids or created_resources found")
        
        # Display raw resource IDs if available
        if resource_ids and isinstance(resource_ids, dict):
            print(f"\nRESOURCE IDs FROM FHIR SERVER:")
            for resource_type, resource_id in resource_ids.items():
                print(f"   {resource_type}: {resource_id}")
        elif resource_ids:
            print(f"\nRESOURCE IDs (raw): {resource_ids}")
        else:
            print(f"\nNo Resource IDs returned!")
        
        return response_data
            
    except Exception as e:
        print(f"Response (raw): {response.text}")
        print(f"Error parsing response: {e}")
        return None

def display_hl7_message_safely(hl7_msg, title="HL7 Message"):
    """
    Displays HL7 message safely in terminal.
    
    Args:
        hl7_msg (str): HL7 message
        title (str): Title for display
    """
    print(f"\n{title}")
    print("─" * 50)
    
    segments = hl7_msg.split('\r')
    for i, segment in enumerate(segments, 1):
        if segment.strip():
            print(f"{i:2d}. {segment}")
    
    print()

def test_duplicate_detection_scenario():
    """
    Tests duplicate detection with realistic operation scheduling:
    1. Send completely random message (different patient)
    2. Send initial operation schedule
    3. Send updated operation schedule with delayed end time (same patient/operation)
    """
    print("\n" + "="*80)
    print("DUPLICATE DETECTION TEST - OPERATION SCHEDULING SCENARIO")
    print("="*80)
    print("Scenario:")
    print("1. Random message (different patient)")
    print("2. Initial operation schedule")
    print("3. Updated schedule - operation end time delayed")
    print("="*80)
    
    # Create simulator instance
    sim = OMG_O19_Generator()
    
    # =================================================================
    # STEP 1: Send completely random message (different patient)
    # =================================================================
    print("\n" + "="*70)
    print("STEP 1: RANDOM MESSAGE (DIFFERENT PATIENT)")
    print("="*70)
    
    random_data = sim.generate_dummy_data()
    random_msg = sim.create_omg_o19_message(random_data)
    
    display_hl7_message_safely(random_msg, "RANDOM MESSAGE - DIFFERENT PATIENT")
    response_random = send_hl7_message(random_msg, "RANDOM MESSAGE")
    
    # =================================================================
    # STEP 2: Send initial operation schedule
    # =================================================================
    print("\n" + "="*70)
    print("STEP 2: INITIAL OPERATION SCHEDULE")
    print("="*70)
    
    # Generate specific data for our test operation
    operation_data = sim.generate_dummy_data()
    
    # Set specific timing for initial schedule (9:00-11:00)
    operation_data['procedure']['start_datetime'] = "202508210900"
    operation_data['procedure']['end_datetime'] = "202508211100"
    operation_data['procedure']['requested_datetime'] = "20250821090000"
    operation_data['procedure']['observation_datetime'] = "20250821110000"
    
    # Make patient identifiable
    operation_data['patient']['id'] = "TESTOP001"
    operation_data['patient']['last_name'] = "OperationTest"
    operation_data['patient']['first_name'] = "Patient"
    
    # Make operation identifiable
    operation_data['order']['placer_order_number'] = "OP-2025-TEST-001"
    
    # Make visit identifiable (CRITICAL for Encounter duplicate detection)
    operation_data['visit']['visit_number'] = "VISIT-TEST-001"
    
    initial_msg = sim.create_omg_o19_message(operation_data)
    
    display_hl7_message_safely(initial_msg, "INITIAL OPERATION SCHEDULE (9:00-11:00)")
    response_1 = send_hl7_message(initial_msg, "INITIAL OPERATION SCHEDULE")
    
    # Extract resource IDs from first message
    patient_id_1 = None
    service_request_id_1 = None
    encounter_id_1 = None
    condition_id_1 = None
    
    if response_1 and 'resource_ids' in response_1:
        resource_ids = response_1['resource_ids']
        if isinstance(resource_ids, dict):
            patient_id_1 = resource_ids.get('Patient')
            service_request_id_1 = resource_ids.get('ServiceRequest')
            encounter_id_1 = resource_ids.get('Encounter')
            condition_id_1 = resource_ids.get('Condition')
        else:
            print(f"   Warning: resource_ids is not a dict: {type(resource_ids)}")
    else:
        print(f"   Warning: No resource_ids in response")
    
    print(f"\nINITIAL SCHEDULE RESOURCE IDs:")
    print(f"   Patient ID: {patient_id_1}")
    print(f"   ServiceRequest ID: {service_request_id_1}")
    print(f"   Encounter ID: {encounter_id_1}")
    print(f"   Condition ID: {condition_id_1}")
    
    # =================================================================
    # STEP 3: Send updated operation schedule (delayed end time)
    # =================================================================
    print("\n" + "="*70)
    print("STEP 3: UPDATED SCHEDULE (DELAYED END TIME)")
    print("="*70)
    
    # Create updated data - same patient, same operation, but delayed end time
    updated_data = operation_data.copy()
    
    # Keep ALL patient identifiers exactly the same for duplicate detection
    updated_data['patient']['id'] = operation_data['patient']['id']
    updated_data['patient']['last_name'] = operation_data['patient']['last_name']
    updated_data['patient']['first_name'] = operation_data['patient']['first_name']
    
    # Keep operation identifiers exactly the same for duplicate detection
    updated_data['order']['placer_order_number'] = operation_data['order']['placer_order_number']
    updated_data['procedure']['ops_code'] = operation_data['procedure']['ops_code']
    
    # Keep visit identifiers exactly the same for duplicate detection  
    updated_data['visit']['visit_number'] = operation_data['visit']['visit_number']
    updated_data['visit']['admission_date'] = operation_data['visit']['admission_date']
    updated_data['visit']['department'] = operation_data['visit']['department']
    
    # Keep diagnosis code exactly the same for duplicate detection
    updated_data['procedure']['diagnosis_code'] = operation_data['procedure']['diagnosis_code']
    updated_data['procedure']['diagnosis_text'] = operation_data['procedure']['diagnosis_text']
    
    # Keep surgeon identifiers exactly the same for duplicate detection
    updated_data['order']['surgeon_id'] = operation_data['order']['surgeon_id'] 
    updated_data['order']['surgeon_name'] = operation_data['order']['surgeon_name']
    
    # Update timing - operation runs longer (9:00-13:00, end time delayed by 2 hours)
    updated_data['procedure']['start_datetime'] = "202508210900"  # Keep same start time
    updated_data['procedure']['end_datetime'] = "202508211300"   # Delay end time by 2 hours
    updated_data['procedure']['requested_datetime'] = "20250821090000"  # Keep same start
    updated_data['procedure']['observation_datetime'] = "20250821130000"  # Update end time
    
    updated_msg = sim.create_omg_o19_message(updated_data)
    
    display_hl7_message_safely(updated_msg, "UPDATED OPERATION SCHEDULE (9:00-13:00)")
    response_2 = send_hl7_message(updated_msg, "UPDATED OPERATION SCHEDULE")
    
    # Extract resource IDs from second message
    patient_id_2 = None
    service_request_id_2 = None
    encounter_id_2 = None
    condition_id_2 = None
    
    if response_2 and 'resource_ids' in response_2:
        resource_ids = response_2['resource_ids']
        if isinstance(resource_ids, dict):
            patient_id_2 = resource_ids.get('Patient')
            service_request_id_2 = resource_ids.get('ServiceRequest')
            encounter_id_2 = resource_ids.get('Encounter')
            condition_id_2 = resource_ids.get('Condition')
        else:
            print(f"   Warning: resource_ids is not a dict: {type(resource_ids)}")
    else:
        print(f"   Warning: No resource_ids in response")
    
    print(f"\nUPDATED SCHEDULE RESOURCE IDs:")
    print(f"   Patient ID: {patient_id_2}")
    print(f"   ServiceRequest ID: {service_request_id_2}")
    print(f"   Encounter ID: {encounter_id_2}")
    print(f"   Condition ID: {condition_id_2}")
    
    # =================================================================
    # RAW DATA COMPARISON
    # =================================================================
    print("\n" + "="*80)
    print("RAW DATA COMPARISON")
    print("="*80)
    
    print("PATIENT ID COMPARISON:")
    print(f"   Initial: {patient_id_1}")
    print(f"   Updated: {patient_id_2}")
    print(f"   Same ID: {patient_id_1 == patient_id_2}")
    
    print("\nSERVICEREQUEST ID COMPARISON:")
    print(f"   Initial: {service_request_id_1}")
    print(f"   Updated: {service_request_id_2}")
    print(f"   Same ID: {service_request_id_1 == service_request_id_2}")
    
    print("\nENCOUNTER ID COMPARISON:")
    print(f"   Initial: {encounter_id_1}")
    print(f"   Updated: {encounter_id_2}")
    print(f"   Same ID: {encounter_id_1 == encounter_id_2}")
    
    print("\nCONDITION ID COMPARISON:")
    print(f"   Initial: {condition_id_1}")
    print(f"   Updated: {condition_id_2}")
    print(f"   Same ID: {condition_id_1 == condition_id_2}")
    
    print("\n" + "="*80)
    print("TEST COMPLETE")
    print("="*80)
    
    return {
        'patient_updated': patient_id_1 == patient_id_2 if patient_id_1 and patient_id_2 else False,
        'service_request_updated': service_request_id_1 == service_request_id_2 if service_request_id_1 and service_request_id_2 else False,
        'encounter_updated': encounter_id_1 == encounter_id_2 if encounter_id_1 and encounter_id_2 else False,
        'condition_updated': condition_id_1 == condition_id_2 if condition_id_1 and condition_id_2 else False
    }

if __name__ == "__main__":
    print("HL7-FHIR Pipeline - Duplicate Detection Test")
    print("="*70)
    print("Testing realistic operation scheduling with timing updates")
    print("="*70)
    
    results = test_duplicate_detection_scenario()
