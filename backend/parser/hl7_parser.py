import hl7
from app.logging import log_to_db

def parse_hl7_message(hl7_str, trace_id):
    """
    Parst und validiert HL7-Nachrichten.
    
    Args:
        hl7_str (str): HL7-Nachricht als String
        trace_id (str): Trace-ID für das Logging
        
    Returns:
        hl7.Message: Geparste HL7-Nachricht
        
    Raises:
        ValueError: Bei Validierungsfehlern
    """
    # Normalize line endings to use \r as segment separators (HL7 standard)
    # HL7 can use either \r or \n as segment separators, but we normalize to \r
    if '\r\n' in hl7_str:
        # Convert Windows line endings to \r
        hl7_str = hl7_str.replace('\r\n', '\r')
    elif '\n' in hl7_str:
        # Convert Unix line endings to \r
        hl7_str = hl7_str.replace('\n', '\r')
    
    # Strip leading/trailing whitespace
    hl7_str = hl7_str.strip()
    
    if not hl7_str.startswith('MSH'):
        log_to_db("HL7 Validation Error: Message does not start with MSH", hl7_str, trace_id)
        raise ValueError("Rejected. Message does not start with MSH. Logged to DB. Fix message structure.")

    try:
        msg = hl7.parse(hl7_str)
    except Exception as e:
        log_to_db(f"HL7 Parse Error: {str(e)}", hl7_str, trace_id)
        raise ValueError(f"Rejected. HL7 parse error: {e}. Logged to DB.")

    try:
        msh_segment = msg.segment('MSH')
        msh_9 = str(msh_segment[9][0]) if len(msh_segment) > 9 and len(msh_segment[9]) > 0 else None
        if msh_9 != 'OMG^O19':
            log_to_db(f"HL7 Validation Error: MSH-9 is not OMG^O19 (found: {msh_9})", hl7_str, trace_id)
            raise ValueError("Rejected. MSH-9 is not OMG^O19. Logged to DB. Fix message structure.")
    except Exception as e:
        log_to_db(f"HL7 Validation Error: Cannot read MSH-9: {e}", hl7_str, trace_id)
        raise ValueError("Rejected. Cannot read MSH-9. Logged to DB. Fix message structure.")

    # Debug: Log all segments found
    found_segments = []
    for segment in msg:
        if hasattr(segment, 'name') and segment.name:
            found_segments.append(segment.name)
        elif hasattr(segment, '__getitem__') and len(segment) > 0:
            # Try to extract segment name from first field
            first_field = segment[0]
            if hasattr(first_field, '__getitem__') and len(first_field) > 0:
                segment_name = str(first_field[0]).strip()
                found_segments.append(segment_name)
    
    log_to_db("HL7 Segments Found", f"Found segments: {found_segments}", trace_id)
    
    required_segments = ['MSH', 'PID', 'PV1', 'ORC']
    missing_segments = []
    
    for seg in required_segments:
        if seg not in found_segments:
            missing_segments.append(seg)
    
    if missing_segments:
        log_to_db(f"HL7 Validation Error: Missing segments: {missing_segments}", hl7_str, trace_id)
        raise ValueError(f"Rejected. Missing segments: {', '.join(missing_segments)}. Logged to DB. Fix message structure.")

    dg1_found = 'DG1' in found_segments
    if not dg1_found:
        log_to_db("WARNING: Optional DG1 segment missing", hl7_str, trace_id)

    return msg

if __name__ == "__main__":
    hl7 = """MSH|^~\&|SENDER|FACILITY|RECEIVER|FACILITY|202402201200||ORM^O01|MSG123|P|2.5\nPID|||123^^^HOSP^MR||DOE^JOHN^^^||19900101|M|||\nOBR|1|||12345^TEST_OP||||202402201300|202402201400"""
    result = parse_hl7_message(hl7)
    print(result)
