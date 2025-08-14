"""
HL7-FHIR Mapping Handlers

Individual segment handlers extracted from the main mapper for better organization.
Each handler contains the exact same functionality as in the original fhir_mapper.py.
"""

from .msh_messageheader_handler import MSHToMessageHeaderHandler
from .pid_patient_handler import PIDToPatientHandler
from .pv1_encounter_handler import PV1ToEncounterHandler
from .orc_servicerequest_handler import ORCToServiceRequestHandler
from .tq1_servicerequest_handler import TQ1ToServiceRequestHandler
from .obr_servicerequest_handler import OBRToServiceRequestHandler
from .dg1_condition_handler import DG1ToConditionHandler

__all__ = [
    'MSHToMessageHeaderHandler',
    'PIDToPatientHandler',
    'PV1ToEncounterHandler',
    'ORCToServiceRequestHandler',
    'TQ1ToServiceRequestHandler',
    'OBRToServiceRequestHandler',
    'DG1ToConditionHandler'
]
