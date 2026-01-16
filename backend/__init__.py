from flask import Flask, render_template
from .config import Config
from .extensions import db, login_manager

def create_app():
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"

    from .models import User

    @login_manager.user_loader
    def load_user(user_id):
        if not user_id:
            return None
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    # blueprints
    from .blueprints.auth import auth_bp
    from .blueprints.admin import admin_bp
    from .blueprints.dept import dept_bp
    from .blueprints.teacher import teacher_bp
    from .blueprints.student import student_bp
    from .blueprints.planning import planning_bp
    from .blueprints.schedule import schedule_bp
    from .blueprints.exporting import exporting_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(dept_bp)
    app.register_blueprint(teacher_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(planning_bp)
    app.register_blueprint(schedule_bp)
    app.register_blueprint(exporting_bp)

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.errorhandler(401)
    def err_401(_):
        return render_template("errors/401.html"), 401

    @app.errorhandler(403)
    def err_403(_):
        return render_template("errors/403.html"), 403

    return app
