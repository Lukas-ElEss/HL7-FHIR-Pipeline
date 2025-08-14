# FHIR-Compliant Local References Implementation

This document describes the implementation of local references within request bundles according to the [FHIR specification](https://linuxforhealth.github.io/FHIR/guides/FHIRServerUsersGuide#48-using-local-references-within-request-bundles).

## Overview

The HL7-FHIR-Pipeline now implements proper FHIR-compliant local references that allow resources within a request bundle to reference each other before they are created on the server. This is essential for maintaining referential integrity when creating multiple interdependent resources in a single transaction.

## Key Features

### 1. Local Identifier Generation
- Each resource in the bundle gets a unique local identifier in the `fullUrl` field
- Uses `urn:uuid:` prefix as recommended by the FHIR specification
- Local identifiers are unique within the bundle

### 2. Reference Resolution
- **Placeholder references**: Legacy `placeholder-patient`, `placeholder-encounter` are resolved to local identifiers
- **Relative references**: References like `Patient/123` are resolved to local identifiers
- **Custom local references**: References like `urn:Patient_1` are preserved for server resolution
- **External references**: HTTP URLs and absolute paths are left unchanged

### 3. FHIR-Compliant Processing Rules
- POST requests are processed before PUT requests (as per FHIR spec)
- No order dependency between defining and referencing entries
- The server automatically resolves local references during bundle processing

## Implementation Details

### Bundle Creation Process

```python
# 1. Generate local identifiers for each resource
local_id = f"urn:uuid:{str(uuid.uuid4())}"

# 2. Create bundle entry with local identifier
bundle_entry = {
    "fullUrl": local_id,
    "resource": resource,
    "request": {
        "method": "POST",  # or PUT
        "url": resource_type
    }
}

# 3. Resolve internal references using local identifiers
HL7Pipeline._resolve_local_references(resource, local_identifiers, trace_id)
```

### Reference Resolution Logic

The system handles different types of references:

1. **Already resolved**: `urn:uuid:...` - no change needed
2. **Custom local**: `urn:Patient_1` - preserved for server resolution
3. **External**: `https://...` or `/...` - no change needed
4. **Placeholder**: `placeholder-patient` - resolved to local identifier
5. **Relative**: `Patient/123` - resolved to local identifier

## Usage Examples

### Basic Local References

```json
{
  "resourceType": "Bundle",
  "type": "transaction",
  "entry": [
    {
      "fullUrl": "urn:uuid:7113a0bb-d9e0-49df-9855-887409388c69",
      "resource": {
        "resourceType": "Patient",
        "identifier": [{"system": "http://hospital.local", "value": "12345"}],
        "name": [{"family": "Doe", "given": ["John"]}]
      },
      "request": {"method": "POST", "url": "Patient"}
    },
    {
      "resource": {
        "resourceType": "Observation",
        "subject": {
          "reference": "urn:uuid:7113a0bb-d9e0-49df-9855-887409388c69"
        },
        "code": {"coding": [{"system": "http://loinc.org", "code": "8302-2"}]}
      },
      "request": {"method": "POST", "url": "Observation"}
    }
  ]
}
```

### Circular References

```json
{
  "resourceType": "Bundle",
  "type": "transaction",
  "entry": [
    {
      "fullUrl": "urn:uuid:encounter-1",
      "resource": {
        "resourceType": "Encounter",
        "reasonReference": [{"reference": "urn:uuid:procedure-1"}]
      },
      "request": {"method": "POST", "url": "Encounter"}
    },
    {
      "fullUrl": "urn:uuid:procedure-1",
      "resource": {
        "resourceType": "Procedure",
        "encounter": {"reference": "urn:uuid:encounter-1"}
      },
      "request": {"method": "POST", "url": "Procedure"}
    }
  ]
}
```

### Relative References

```json
{
  "resourceType": "Bundle",
  "type": "transaction",
  "entry": [
    {
      "fullUrl": "https://fhirserver1:9443/fhir-server/api/v4/Patient/new",
      "resource": {
        "resourceType": "Patient",
        "identifier": [{"system": "http://hospital.local", "value": "new"}]
      },
      "request": {"method": "POST", "url": "Patient"}
    },
    {
      "resource": {
        "resourceType": "Observation",
        "subject": {"reference": "Patient/new"}
      },
      "request": {"method": "POST", "url": "Observation"}
    }
  ]
}
```

## Testing

Run the comprehensive test suite to verify local reference functionality:

```bash
cd backend
source venv/bin/activate
python test_local_references.py
```

The test suite covers:
- ✅ Basic local reference creation
- ✅ Relative reference resolution
- ✅ Circular reference handling
- ✅ Bundle validation
- ✅ FHIR specification compliance

## Migration from Legacy System

### Old Placeholder System
```python
# Old way (deprecated)
"subject": {"reference": "placeholder-patient"}
"encounter": {"reference": "placeholder-encounter"}
```

### New Local Reference System
```python
# New way - automatic resolution
"subject": {"reference": "placeholder-patient"}  # Still works, auto-resolved
"encounter": {"reference": "placeholder-encounter"}  # Still works, auto-resolved

# Or use custom local identifiers
"subject": {"reference": "urn:Patient_1"}
"encounter": {"reference": "urn:Encounter_1"}
```

## FHIR Server Behavior

According to the [FHIR specification](https://linuxforhealth.github.io/FHIR/guides/FHIRServerUsersGuide#481-processing-rules):

1. **Local identifiers** must be defined via `Bundle.entry.fullUrl`
2. **Local references** use the local identifier (e.g., `urn:uuid:...`)
3. **Processing order**: POST requests before PUT requests
4. **No order dependency** between defining and referencing entries
5. **Server resolution**: The FHIR server automatically resolves local references during bundle processing

## Benefits

1. **FHIR Compliance**: Follows the official FHIR specification for local references
2. **Referential Integrity**: Maintains relationships between resources during creation
3. **Flexibility**: Supports multiple reference patterns (placeholder, relative, custom)
4. **Performance**: Single transaction for multiple interdependent resources
5. **Maintainability**: Clean, well-documented implementation

## Troubleshooting

### Common Issues

1. **References not resolved**: Check that resources have proper `fullUrl` values
2. **Circular reference errors**: Ensure all referenced resources exist in the bundle
3. **Invalid reference format**: Verify reference syntax follows FHIR standards

### Debug Information

The system provides comprehensive logging:
- `local_identifiers_generated`: Number of local identifiers created
- `bundle_ordering`: POST/PUT request ordering
- `reference_resolved`: Successful reference resolutions
- `reference_warning`: Failed reference resolutions

## Future Enhancements

1. **Advanced reference matching**: Support for identifier-based reference resolution
2. **Reference validation**: Pre-flight validation of reference integrity
3. **Performance optimization**: Caching of frequently used reference patterns
4. **Extended reference types**: Support for more complex reference scenarios
