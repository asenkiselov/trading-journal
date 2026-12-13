from fastapi import Request
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError


def database_url(settings):
    return URL.create(
        "postgresql+psycopg",
        username=settings.db_user,
        password=settings.db_password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )


def make_engine(settings):
    return create_engine(
        database_url(settings),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
        # error messages and logs never repeat what was sent, such as a password hash
        hide_parameters=True,
    )


def database_is_up(request: Request) -> bool:
    try:
        with request.app.state.engine.connect() as connection:
            connection.execute(text("select 1"))
    except SQLAlchemyError:
        return False
    return True
