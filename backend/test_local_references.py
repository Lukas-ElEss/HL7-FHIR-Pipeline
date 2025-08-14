#!/usr/bin/env python3
"""
Test script for FHIR-compliant local references within request bundles.

This script tests the implementation of local references according to the FHIR specification:
https://linuxforhealth.github.io/FHIR/guides/FHIRServerUsersGuide#48-using-local-references-within-request-bundles
"""

import json
import sys
import os

# Add the backend directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from app.pipeline import HL7Pipeline

def test_local_reference_creation():
    """Test that local references are created correctly in bundles."""
    print("🧪 Testing FHIR-compliant local reference creation...")
    
    # Sample FHIR resources with placeholder references
    fhir_resources = [
        {
            "resourceType": "Patient",
            "identifier": [{"system": "http://hospital.local/patient-id", "value": "12345"}],
            "name": [{"family": "Doe", "given": ["John"]}],
            "gender": "male"
        },
        {
            "resourceType": "Encounter",
            "identifier": [{"system": "http://hospital.local/encounter-id", "value": "E001"}],
            "status": "active",
            "subject": {"reference": "placeholder-patient"},
            "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB"}
        },
        {
            "resourceType": "ServiceRequest",
            "identifier": [{"system": "http://hospital.local/order-id", "value": "O001"}],
            "intent": "order",
            "subject": {"reference": "placeholder-patient"},
            "encounter": {"reference": "placeholder-encounter"},
            "code": {"coding": [{"system": "http://snomed.info/sct", "code": "71388002"}]}
        }
    ]
    
    # Create bundle using the new FHIR-compliant method
    trace_id = "test-trace-123"
    bundle = HL7Pipeline._create_fhir_compliant_bundle(fhir_resources, trace_id)
    
    # Verify bundle structure
    assert bundle["resourceType"] == "Bundle", "Bundle resourceType should be 'Bundle'"
    assert bundle["type"] == "transaction", "Bundle type should be 'transaction'"
    assert len(bundle["entry"]) == 3, f"Bundle should have 3 entries, got {len(bundle['entry'])}"
    
    print("✅ Bundle structure is correct")
    
    # Verify local identifiers are generated
    local_ids = set()
    for entry in bundle["entry"]:
        assert "fullUrl" in entry, "Each entry should have a fullUrl"
        assert entry["fullUrl"].startswith("urn:uuid:"), "fullUrl should start with 'urn:uuid:'"
        local_ids.add(entry["fullUrl"])
        
        assert "resource" in entry, "Each entry should have a resource"
        assert "request" in entry, "Each entry should have a request"
        assert "method" in entry["request"], "Each request should have a method"
        assert "url" in entry["request"], "Each request should have a url"
    
    assert len(local_ids) == 3, "Should have 3 unique local identifiers"
    print("✅ Local identifiers generated correctly")
    
    # Verify references are resolved
    patient_entry = None
    encounter_entry = None
    service_request_entry = None
    
    for entry in bundle["entry"]:
        resource_type = entry["resource"]["resourceType"]
        if resource_type == "Patient":
            patient_entry = entry
        elif resource_type == "Encounter":
            encounter_entry = entry
        elif resource_type == "ServiceRequest":
            service_request_entry = entry
    
    # Check that Encounter references Patient
    assert encounter_entry is not None, "Encounter entry should exist"
    encounter_subject_ref = encounter_entry["resource"]["subject"]["reference"]
    assert encounter_subject_ref.startswith("urn:uuid:"), "Encounter subject reference should be resolved to local ID"
    
    # Check that ServiceRequest references both Patient and Encounter
    assert service_request_entry is not None, "ServiceRequest entry should exist"
    service_request_subject_ref = service_request_entry["resource"]["subject"]["reference"]
    service_request_encounter_ref = service_request_entry["resource"]["encounter"]["reference"]
    
    assert service_request_subject_ref.startswith("urn:uuid:"), "ServiceRequest subject reference should be resolved to local ID"
    assert service_request_encounter_ref.startswith("urn:uuid:"), "ServiceRequest encounter reference should be resolved to local ID"
    
    print("✅ Local references resolved correctly")
    
    # Verify POST/PUT ordering (POST should come before PUT)
    post_entries = [e for e in bundle["entry"] if e["request"]["method"] == "POST"]
    put_entries = [e for e in bundle["entry"] if e["request"]["method"] == "PUT"]
    
    # All entries should be POST since we're creating new resources
    assert len(post_entries) == 3, "All entries should be POST requests for new resources"
    assert len(put_entries) == 0, "No PUT requests should exist for new resources"
    
    print("✅ Request method ordering is correct")
    
    return bundle

def test_relative_reference_resolution():
    """Test that relative references are resolved correctly."""
    print("\n🧪 Testing relative reference resolution...")
    
    # Test resources with relative references
    fhir_resources = [
        {
            "resourceType": "Patient",
            "identifier": [{"system": "http://hospital.local/patient-id", "value": "12345"}],
            "name": [{"family": "Smith", "given": ["Jane"]}],
            "gender": "female"
        },
        {
            "resourceType": "Observation",
            "identifier": [{"system": "http://hospital.local/obs-id", "value": "OBS001"}],
            "status": "final",
            "subject": {"reference": "Patient/12345"},  # Relative reference
            "code": {"coding": [{"system": "http://loinc.org", "code": "8302-2"}]}
        }
    ]
    
    trace_id = "test-trace-456"
    bundle = HL7Pipeline._create_fhir_compliant_bundle(fhir_resources, trace_id)
    
    # Verify that relative reference was resolved
    observation_entry = None
    for entry in bundle["entry"]:
        if entry["resource"]["resourceType"] == "Observation":
            observation_entry = entry
            break
    
    assert observation_entry is not None, "Observation entry should exist"
    subject_ref = observation_entry["resource"]["subject"]["reference"]
    assert subject_ref.startswith("urn:uuid:"), "Relative reference should be resolved to local ID"
    
    print("✅ Relative references resolved correctly")

def test_circular_references():
    """Test that circular references are handled correctly."""
    print("\n🧪 Testing circular reference handling...")
    
    # Test resources with circular references (as per FHIR spec example)
    fhir_resources = [
        {
            "resourceType": "Encounter",
            "identifier": [{"system": "http://hospital.local/encounter-id", "value": "E002"}],
            "status": "active",
            "reasonReference": [{"reference": "urn:Procedure_1"}],  # Custom local reference
            "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB"}
        },
        {
            "resourceType": "Procedure",
            "identifier": [{"system": "http://hospital.local/procedure-id", "value": "P001"}],
            "status": "completed",
            "encounter": {"reference": "urn:Encounter_1"},  # Custom local reference
            "code": {"coding": [{"system": "http://snomed.info/sct", "code": "71388002"}]}
        }
    ]
    
    trace_id = "test-trace-789"
    bundle = HL7Pipeline._create_fhir_compliant_bundle(fhir_resources, trace_id)
    
    # Verify that circular references are preserved as custom local identifiers
    # The FHIR server will resolve these automatically during bundle processing
    encounter_entry = None
    procedure_entry = None
    
    for entry in bundle["entry"]:
        resource_type = entry["resource"]["resourceType"]
        if resource_type == "Encounter":
            encounter_entry = entry
        elif resource_type == "Procedure":
            procedure_entry = entry
    
    assert encounter_entry is not None, "Encounter entry should exist"
    assert procedure_entry is not None, "Procedure entry should exist"
    
    # Check that custom local references are preserved (server resolves them)
    encounter_reason_ref = encounter_entry["resource"]["reasonReference"][0]["reference"]
    procedure_encounter_ref = procedure_entry["resource"]["encounter"]["reference"]
    
    # Custom local references should be preserved as-is
    # The server will resolve urn:Procedure_1 to the actual Procedure resource
    # and urn:Encounter_1 to the actual Encounter resource during processing
    assert encounter_reason_ref == "urn:Procedure_1", "Encounter reasonReference should preserve custom local reference"
    assert procedure_encounter_ref == "urn:Encounter_1", "Procedure encounter reference should preserve custom local reference"
    
    print("✅ Circular references handled correctly - custom local references preserved")

def test_bundle_validation():
    """Test that the generated bundle is valid according to FHIR specification."""
    print("\n🧪 Testing bundle validation...")
    
    bundle = test_local_reference_creation()
    
    # Validate bundle structure
    required_fields = ["resourceType", "type", "entry"]
    for field in required_fields:
        assert field in bundle, f"Bundle should contain required field: {field}"
    
    # Validate each entry
    for i, entry in enumerate(bundle["entry"]):
        required_entry_fields = ["fullUrl", "resource", "request"]
        for field in required_entry_fields:
            assert field in entry, f"Entry {i} should contain required field: {field}"
        
        # Validate request structure
        request = entry["request"]
        required_request_fields = ["method", "url"]
        for field in required_request_fields:
            assert field in request, f"Entry {i} request should contain required field: {field}"
        
        # Validate resource structure
        resource = entry["resource"]
        assert "resourceType" in resource, f"Entry {i} resource should contain resourceType"
    
    print("✅ Bundle validation passed")

def main():
    """Run all tests."""
    print("🚀 Starting FHIR-compliant local reference tests...\n")
    
    try:
        test_local_reference_creation()
        test_relative_reference_resolution()
        test_circular_references()
        test_bundle_validation()
        
        print("\n🎉 All tests passed! The FHIR-compliant local reference system is working correctly.")
        
        # Show example bundle
        print("\n📋 Example generated bundle:")
        bundle = HL7Pipeline._create_fhir_compliant_bundle([
            {
                "resourceType": "Patient",
                "identifier": [{"system": "http://hospital.local/patient-id", "value": "12345"}],
                "name": [{"family": "Test", "given": ["User"]}],
                "gender": "unknown"
            }
        ], "example-trace")
        
        print(json.dumps(bundle, indent=2))
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
