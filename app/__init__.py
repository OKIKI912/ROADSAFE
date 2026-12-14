import os
from flask import Flask
from app.database import Database

def create_app():
    app = Flask(__name__)

    app.config["SECRET_KEY"] = os.environ.get(
        "SECRET_KEY",
        "roadsafe-local-development-key"
    )

    database = Database()
    database.initialize()
    app.extensions["roadsafe_db"] = database

    from app.routes import main
    app.register_blueprint(main)

    return app
