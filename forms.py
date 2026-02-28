from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, TextAreaField
from wtforms.validators import (
    DataRequired,
    Length,
    EqualTo,
)
from flask_wtf.file import FileField, FileAllowed


class RegisterForm(FlaskForm):
    username = StringField(
        "Имя пользователя",
        validators=[
            DataRequired(),
            Length(min=3, max=50),
        ],
    )
    password = PasswordField(
        "Пароль",
        validators=[DataRequired(), Length(min=6, max=128)],
    )
    confirm_password = PasswordField(
        "Подтверждение пароля",
        validators=[
            DataRequired(),
            EqualTo("password", message="Пароли должны совпадать"),
        ],
    )
    submit = SubmitField("Зарегистрироваться")


class LoginForm(FlaskForm):
    username = StringField("Имя пользователя", validators=[DataRequired()])
    password = PasswordField("Пароль", validators=[DataRequired()])
    submit = SubmitField("Войти")


class ThreadForm(FlaskForm):
    title = StringField(
        "Заголовок",
        validators=[DataRequired(), Length(min=1, max=255)],
    )
    content = TextAreaField("Сообщение", validators=[DataRequired()])
    image = FileField(
        "Изображение (опционально)",
        validators=[FileAllowed(["jpg", "jpeg", "png", "gif"], "Недопустимый формат файла")],
    )
    submit = SubmitField("Создать тред")


class PostForm(FlaskForm):
    content = TextAreaField("Ответ", validators=[DataRequired()])
    image = FileField(
        "Изображение (опционально)",
        validators=[FileAllowed(["jpg", "jpeg", "png", "gif"], "Недопустимый формат файла")],
    )
    submit = SubmitField("Ответить")

