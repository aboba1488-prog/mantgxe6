import os

from flask import (
    Flask,
    render_template,
    redirect,
    url_for,
    flash,
    request,
    abort,
)
from flask_login import (
    LoginManager,
    login_user,
    logout_user,
    login_required,
    current_user,
)
from flask_wtf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.exceptions import RequestEntityTooLarge

from models import db, User, Board, Thread, Post
from forms import RegisterForm, LoginForm, ThreadForm, PostForm
from utils import save_image, delete_image


def create_app() -> Flask:
    app = Flask(__name__)

    # Basic config; can be overridden by environment variables.
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
    db_path = os.environ.get("DATABASE_URL") or "sqlite:///forum.db"
    app.config["SQLALCHEMY_DATABASE_URI"] = db_path
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # File upload config
    app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")
    # 5 MB limit
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

    db.init_app(app)

    login_manager = LoginManager(app)
    login_manager.login_view = "login"
    login_manager.login_message = "Пожалуйста, войдите, чтобы продолжить."

    CSRFProtect(app)

    # Инициализация БД и стартовых досок для Flask 3 (без before_first_request)
    with app.app_context():
        db.create_all()
        desired_boards = [
            # Keep classic /b/ and map any previous "bred" back to "b"
            {"old": "b", "new": "b", "description": "Бред"},
            {"old": "bred", "new": "b", "description": "Бред"},
            {"old": "бред", "new": "b", "description": "Бред"},

            # /mods/ board
            {"old": "tech", "new": "mods", "description": "Моды"},
            {"old": "mody", "new": "mods", "description": "Моды"},
            {"old": "моды", "new": "mods", "description": "Моды"},

            # Third board (keep 3 boards total)
            {"old": "games", "new": "cars", "description": "Машинкээээ"},
            {"old": "mashinkeeee", "new": "cars", "description": "Машинкээээ"},
            {"old": "машинкээээ", "new": "cars", "description": "Машинкээээ"},
        ]

        for item in desired_boards:
            old_name = item["old"]
            new_name = item["new"]
            desc = item["description"]

            old_board = Board.query.filter_by(name=old_name).first()
            new_board = Board.query.filter_by(name=new_name).first()

            if old_board and (new_board is None or new_board.id == old_board.id):
                old_board.name = new_name
                old_board.description = desc
                continue

            if old_board and new_board and new_board.id != old_board.id:
                # If both exist, move threads from old -> new, then delete old.
                Thread.query.filter_by(board_id=old_board.id).update({"board_id": new_board.id})
                db.session.delete(old_board)
                new_board.description = desc
                continue

            if new_board:
                new_board.description = desc
                continue

            db.session.add(Board(name=new_name, description=desc))

        db.session.commit()

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))

    def admin_required():
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)

    @app.context_processor
    def inject_now():
        return {}

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("403.html"), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("404.html"), 404

    @app.errorhandler(500)
    def internal_error(e):
        db.session.rollback()
        return render_template("500.html"), 500

    @app.errorhandler(RequestEntityTooLarge)
    def handle_large_file(e):
        flash("Файл слишком большой (максимум 5 МБ).", "danger")
        return redirect(request.referrer or url_for("index"))

    @app.route("/")
    def index():
        boards = Board.query.order_by(Board.name).all()
        return render_template("index.html", boards=boards)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("index"))

        form = RegisterForm()
        if form.validate_on_submit():
            existing = User.query.filter_by(username=form.username.data).first()
            if existing:
                flash("Имя пользователя уже занято.", "danger")
                return render_template("register.html", form=form)

            hashed = generate_password_hash(form.password.data)
            user = User(username=form.username.data, password_hash=hashed)
            db.session.add(user)
            db.session.commit()
            flash("Регистрация успешна. Теперь вы можете войти.", "success")
            return redirect(url_for("login"))

        return render_template("register.html", form=form)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("index"))

        form = LoginForm()
        if form.validate_on_submit():
            user = User.query.filter_by(username=form.username.data).first()
            if user is None or not check_password_hash(user.password_hash, form.password.data):
                flash("Неверное имя пользователя или пароль.", "danger")
                return render_template("login.html", form=form)

            if user.banned:
                flash("Этот пользователь забанен.", "danger")
                return render_template("login.html", form=form)

            login_user(user)
            flash("Вы успешно вошли.", "success")
            next_page = request.args.get("next")
            return redirect(next_page or url_for("index"))

        return render_template("login.html", form=form)

    @app.route("/logout")
    @login_required
    def logout():
        logout_user()
        flash("Вы вышли из системы.", "success")
        return redirect(url_for("index"))

    @app.route("/board/<int:board_id>")
    def board_view(board_id: int):
        board = Board.query.get_or_404(board_id)
        page = request.args.get("page", 1, type=int)
        per_page = 10

        threads_pagination = (
            Thread.query.filter_by(board_id=board.id)
            .order_by(Thread.updated_at.desc())
            .paginate(page=page, per_page=per_page, error_out=False)
        )

        # Prefetch first posts for previews
        thread_first_posts: dict[int, Post | None] = {}
        for thread in threads_pagination.items:
            first_post = Post.query.filter_by(thread_id=thread.id).order_by(Post.created_at.asc()).first()
            thread_first_posts[thread.id] = first_post

        return render_template(
            "board.html",
            board=board,
            threads_pagination=threads_pagination,
            thread_first_posts=thread_first_posts,
        )

    @app.route("/board/<int:board_id>/create", methods=["GET", "POST"])
    @login_required
    def create_thread(board_id: int):
        board = Board.query.get_or_404(board_id)
        form = ThreadForm()
        if form.validate_on_submit():
            thread = Thread(
                board_id=board.id,
                user_id=current_user.id,
                title=form.title.data,
            )
            db.session.add(thread)
            db.session.flush()

            image_url = None
            if form.image.data:
                image_url = save_image(form.image.data, app.config["UPLOAD_FOLDER"])

            post = Post(
                thread_id=thread.id,
                user_id=current_user.id,
                content=form.content.data,
                image_url=image_url,
            )
            db.session.add(post)
            db.session.commit()

            flash("Тред создан.", "success")
            return redirect(url_for("thread_view", thread_id=thread.id))

        return render_template("create_thread.html", board=board, form=form)

    @app.route("/thread/<int:thread_id>")
    def thread_view(thread_id: int):
        thread = Thread.query.get_or_404(thread_id)
        posts = (
            Post.query.filter_by(thread_id=thread.id)
            .order_by(Post.created_at.asc())
            .all()
        )
        form = PostForm()
        return render_template(
            "thread.html",
            thread=thread,
            posts=posts,
            form=form,
        )

    @app.route("/thread/<int:thread_id>/reply", methods=["POST"])
    @login_required
    def reply_thread(thread_id: int):
        thread = Thread.query.get_or_404(thread_id)
        form = PostForm()
        if form.validate_on_submit():
            image_url = None
            if form.image.data:
                image_url = save_image(form.image.data, app.config["UPLOAD_FOLDER"])

            post = Post(
                thread_id=thread.id,
                user_id=current_user.id,
                content=form.content.data,
                image_url=image_url,
            )
            db.session.add(post)

            # Touch updated_at for sorting by last activity.
            thread.updated_at = post.created_at

            db.session.commit()
            flash("Ответ добавлен.", "success")
        else:
            flash("Ошибка при отправке ответа.", "danger")

        return redirect(url_for("thread_view", thread_id=thread.id))

    @app.route("/user/<username>")
    def user_profile(username: str):
        user = User.query.filter_by(username=username).first_or_404()
        posts = (
            Post.query.filter_by(user_id=user.id)
            .order_by(Post.created_at.desc())
            .limit(50)
            .all()
        )
        posts_count = Post.query.filter_by(user_id=user.id).count()
        return render_template(
            "profile.html",
            profile_user=user,
            posts=posts,
            posts_count=posts_count,
        )

    @app.route("/post/<int:post_id>/delete", methods=["POST"])
    @login_required
    def delete_post(post_id: int):
        post = Post.query.get_or_404(post_id)
        if not (current_user.is_admin or current_user.id == post.user_id):
            abort(403)

        thread_id = post.thread_id
        delete_image(app.static_folder, post.image_url)
        db.session.delete(post)
        db.session.commit()
        flash("Пост удалён.", "success")
        return redirect(url_for("thread_view", thread_id=thread_id))

    @app.route("/thread/<int:thread_id>/delete", methods=["POST"])
    @login_required
    def delete_thread(thread_id: int):
        admin_required()
        thread = Thread.query.get_or_404(thread_id)

        # Delete images for all posts in this thread before deleting records.
        for post in thread.posts:
            delete_image(app.static_folder, post.image_url)

        board_id = thread.board_id
        db.session.delete(thread)
        db.session.commit()
        flash("Тред удалён.", "success")
        return redirect(url_for("board_view", board_id=board_id))

    @app.route("/user/<int:user_id>/ban", methods=["POST"])
    @login_required
    def ban_user(user_id: int):
        admin_required()
        user = db.session.get(User, user_id)
        if user is None:
            abort(404)
        if user.is_admin:
            flash("Нельзя забанить администратора.", "danger")
            return redirect(request.referrer or url_for("index"))

        user.banned = True
        db.session.commit()
        flash(f"Пользователь {user.username} забанен.", "success")
        return redirect(request.referrer or url_for("index"))

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(debug=True)

