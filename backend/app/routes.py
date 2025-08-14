from flask import Blueprint, request, jsonify
from app.pipeline import HL7Pipeline
from app.logging import get_logs, get_log_by_id
import logging
import time

api = Blueprint('api', __name__)

@api.route('/api/hl7', methods=['POST'])
def hl7_endpoint():
    """
    Endpunkt für HL7-Nachrichtenverarbeitung.
    
    Returns:
        tuple: JSON-Antwort und HTTP-Statuscode
    """
    try:
        # Validate content type
        if not request.content_type or 'text/plain' not in request.content_type:
            return jsonify({
                "error": "Invalid content type",
                "error_type": "CONTENT_TYPE_ERROR",
                "message": "Content-Type must be text/plain for HL7 messages"
            }), 400
        
        # Get raw HL7 message
        hl7_msg = request.data.decode('utf-8', errors='replace')
        
        # Validate message length
        if len(hl7_msg.strip()) < 10:
            return jsonify({
                "error": "Message too short",
                "error_type": "MESSAGE_LENGTH_ERROR",
                "message": "HL7 message must be at least 10 characters long"
            }), 400
        
        # Validate MSH segment
        if not hl7_msg.strip().startswith('MSH'):
            return jsonify({
                "error": "Invalid HL7 message",
                "error_type": "MSH_VALIDATION_ERROR",
                "message": "HL7 message must start with MSH segment"
            }), 400
        
        # Debug logging
        logger = logging.getLogger(__name__)
        logger.info("=== DEBUG: Raw HL7 message received ===")
        logger.info(f"Message length: {len(hl7_msg)}")
        logger.info(f"Contains \\r: {'\\r' in hl7_msg}")
        logger.info(f"Contains \\n: {'\\n' in hl7_msg}")
        logger.info(f"First 200 chars: {repr(hl7_msg[:200])}")
        logger.info(f"Last 200 chars: {repr(hl7_msg[-200:])}")
        
        # Write to debug file
        with open('/tmp/hl7_debug.log', 'a') as f:
            f.write(f"=== DEBUG: Raw HL7 message received ===\n")
            f.write(f"Message length: {len(hl7_msg)}\n")
            f.write(f"Contains \\r: {'\\r' in hl7_msg}\n")
            f.write(f"Contains \\n: {'\\n' in hl7_msg}\n")
            f.write(f"First 200 chars: {repr(hl7_msg[:200])}\n")
            f.write(f"Last 200 chars: {repr(hl7_msg[-200:])}\n")
            f.write("="*50 + "\n")
        
        # Process HL7 message through pipeline
        result = HL7Pipeline.process(hl7_msg)
        
        # Return appropriate HTTP status based on result
        http_status = result.get('http_status', 200)
        
        # Add additional metadata
        response_data = {
            "success": result.get('status') == 'success',
            "trace_id": result.get('trace_id'),
            "timestamp": result.get('timestamp'),
            "processing_time_ms": result.get('processing_time_ms'),
            **result
        }
        
        return jsonify(response_data), http_status
        
    except UnicodeDecodeError as e:
        return jsonify({
            "error": "Encoding error",
            "error_type": "ENCODING_ERROR",
            "message": f"Failed to decode message: {str(e)}"
        }), 400
    except Exception as e:
        return jsonify({
            "error": "Internal server error",
            "error_type": "INTERNAL_ERROR",
            "message": str(e)
        }), 500

@api.route('/api/hl7/validate', methods=['POST'])
def validate_hl7_endpoint():
    """
    Endpunkt für HL7-Nachrichtenvalidierung ohne FHIR-Server-Kommunikation.
    
    Returns:
        tuple: JSON-Antwort mit Validierungsergebnis
    """
    try:
        hl7_msg = request.data.decode('utf-8', errors='replace')
        
        # Basic validation
        validation_result = {
            "valid": True,
            "errors": [],
            "warnings": [],
            "segments_found": []
        }
        
        # Check MSH
        if not hl7_msg.strip().startswith('MSH'):
            validation_result["valid"] = False
            validation_result["errors"].append("Message must start with MSH segment")
        
        # Parse segments
        segments = hl7_msg.strip().split('\r')
        if '\n' in hl7_msg:
            segments = hl7_msg.strip().split('\n')
        
        for segment in segments:
            if segment.strip():
                seg_name = segment.split('|')[0] if '|' in segment else segment[:3]
                validation_result["segments_found"].append(seg_name)
        
        # Check required segments
        required_segments = ['MSH', 'PID', 'PV1', 'ORC']
        missing_segments = [seg for seg in required_segments if seg not in validation_result["segments_found"]]
        
        if missing_segments:
            validation_result["valid"] = False
            validation_result["errors"].append(f"Missing required segments: {', '.join(missing_segments)}")
        
        # Check optional segments
        optional_segments = ['OBR', 'TQ1', 'DG1']
        for seg in optional_segments:
            if seg not in validation_result["segments_found"]:
                validation_result["warnings"].append(f"Optional segment {seg} not found")
        
        http_status = 200 if validation_result["valid"] else 400
        return jsonify(validation_result), http_status
        
    except Exception as e:
        return jsonify({
            "valid": False,
            "error": str(e)
        }), 400

@api.route('/api/fhir/patient', methods=['GET'])
def get_patient():
    """
    Endpunkt zum Abrufen von Patientendaten.
    
    Returns:
        tuple: JSON-Antwort mit Patientendaten und HTTP-Statuscode
    """
    lastname = request.args.get('lastname', '')
    return jsonify({
        "resourceType": "Patient",
        "id": "example-patient-id",
        "name": [{"family": lastname or "DOE", "given": ["JOHN"]}],
        "birthDate": "1990-01-01",
        "gender": "male"
    })

@api.route('/api/logs', methods=['GET'])
def api_get_logs():
    """
    Endpunkt zum Abrufen von Logs.
    
    Returns:
        tuple: JSON-Antwort mit Logs und HTTP-Statuscode
    """
    trace_id = request.args.get('trace_id')
    logs = get_logs(trace_id)
    logs_json = [
        {"id": l[0], "trace_id": l[1], "timestamp": l[2], "step": l[3], "data": l[4]} for l in logs
    ]
    return jsonify(logs_json)

@api.route('/api/logs/<trace_id>', methods=['GET'])
def api_get_logs_by_trace(trace_id):
    """
    Endpunkt zum Abrufen von Logs nach Trace-ID.
    
    Args:
        trace_id (str): Trace-ID für die Filterung
        
    Returns:
        tuple: JSON-Antwort mit gefilterten Logs und HTTP-Statuscode
    """
    logs = get_logs(trace_id)
    logs_json = [
        {"id": l[0], "trace_id": l[1], "timestamp": l[2], "step": l[3], "data": l[4]} for l in logs
    ]
    return jsonify(logs_json)

@api.route('/api/health', methods=['GET'])
def health_check():
    """
    Health check endpoint für Monitoring.
    
    Returns:
        tuple: JSON-Antwort mit Systemstatus
    """
    try:
        # Basic health check
        return jsonify({
            "status": "healthy",
            "timestamp": time.time(),
            "version": "1.0.0"
        }), 200
    except Exception as e:
        return jsonify({
            "status": "unhealthy",
            "error": str(e),
            "timestamp": time.time()
        }), 500
