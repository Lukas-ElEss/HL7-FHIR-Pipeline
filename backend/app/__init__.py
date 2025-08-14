from flask import Flask
from flask_cors import CORS
from .routes import api

def create_app():
    """
    Erstellt und konfiguriert die Flask-Anwendung.
    
    Returns:
        Flask: Konfigurierte Flask-Anwendung
    """
    app = Flask(__name__)
    CORS(app)
    app.register_blueprint(api)

    @app.route('/')
    def index():
        """
        Hauptroute der Anwendung.
        
        Returns:
            str: Willkommensnachricht
        """
        return 'HL7-FHIR-Pipeline Backend läuft!'

    return app
