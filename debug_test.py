try:
    import flask
    print("Flask ok")
    import flask_sqlalchemy
    print("SQLAlchemy ok")
    import models
    print("Models ok")
    from app import app
    print("App ok")
except Exception as e:
    import traceback
    traceback.print_exc()
