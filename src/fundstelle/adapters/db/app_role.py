"""The role of the running service with the least rights it can work with (12, A01; T-S-10).

Migrations and the commands of the operator keep using the role of the owner.
"""

import re
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, String, bindparam, inspect, text
from sqlalchemy.exc import SQLAlchemyError

from fundstelle.domain.errors import FundstelleError

ROLE = "fundstelle_app"

# Every table of `models` needs a line here; a test compares both. A table that does not
# exist yet is skipped, a table without a line, such as alembic_version, stays closed.
# DELETE only where a retention period applies.
TABLE_RIGHTS = {
    "documents": "SELECT",
    "sections": "SELECT",
    "section_embeddings": "SELECT",
    "query_log": "SELECT, INSERT, DELETE",
    "llm_usage": "SELECT, INSERT, UPDATE",
    "answer_reports": "SELECT, INSERT, DELETE",
    "rate_counters": "SELECT, INSERT, UPDATE, DELETE",
}
_SEQUENCE_RIGHTS = {"query_log_id_seq": "USAGE", "answer_reports_id_seq": "USAGE"}

# The password becomes part of an address, where other characters would have to be encoded.
_PASSWORD = re.compile(r"[A-Za-z0-9_-]{24,}")


class AppRoleError(FundstelleError):
    """The role cannot be set up. The message never quotes a statement or the password."""


def set_up_app_role(engine: Engine, password: str) -> int:
    """Create the role if it is missing, set rights, login and password; count its tables."""
    if not _PASSWORD.fullmatch(password):
        raise AppRoleError(
            f"Das Passwort für {ROLE} braucht mindestens 24 Zeichen."
            " Erlaubt sind Buchstaben ohne Umlaute, Ziffern, - und _"
        )
    # Neon refuses a password that was hashed here, so it travels inside the encrypted
    # connection. `literal_execute`, because PostgreSQL takes no parameters in this statement.
    login = text(f"ALTER ROLE {ROLE} LOGIN PASSWORD :password").bindparams(
        bindparam("password", password, String, literal_execute=True)
    )
    with _transaction(engine) as connection:
        if not _exists(connection):
            connection.execute(text(f"CREATE ROLE {ROLE} NOLOGIN"))
        count = _set_rights(connection)
        connection.execute(login)
    return count


def refresh_app_role(engine: Engine) -> bool:
    """Set the rights again, for tables of a new migration; False if there is no such role."""
    with _transaction(engine) as connection:
        if not _exists(connection):
            return False
        _set_rights(connection)
    return True


@contextmanager
def _transaction(engine: Engine) -> Iterator[Connection]:
    """All or nothing. Neon checks a password at the commit, so that may fail as well."""
    with engine.connect() as connection:
        try:
            yield connection
            connection.commit()
        except SQLAlchemyError as error:
            state = getattr(getattr(error, "orig", None), "sqlstate", None) or "unbekannt"
            raise AppRoleError(
                f"Die Datenbank lehnt es ab, {ROLE} einzurichten (SQLSTATE {state})."
                " Nötig ist die Eigentümerrolle, die auch die Migrationen ausführt."
                " Neon lehnt außerdem zu einfache Passwörter ab"
            ) from None


def _exists(connection: Connection) -> bool:
    query = text("SELECT count(*) FROM pg_roles WHERE rolname = :role")
    return bool(connection.scalar(query, {"role": ROLE}))


def _set_rights(connection: Connection) -> int:
    inspector = inspect(connection)
    tables = TABLE_RIGHTS.keys() & set(inspector.get_table_names())
    if not tables:
        raise AppRoleError("Die Tabellen fehlen. Bitte zuerst 'fundstelle db upgrade' ausführen")
    _reject_inherited_rights(connection)
    database = connection.scalar(text("SELECT quote_ident(current_database())"))
    statements = [
        # Everybody may do both by default, the first one up to PostgreSQL 14.
        "REVOKE CREATE ON SCHEMA public FROM PUBLIC",
        f"REVOKE TEMPORARY ON DATABASE {database} FROM PUBLIC",
        f"GRANT USAGE ON SCHEMA public TO {ROLE}",
    ]
    sequences = _SEQUENCE_RIGHTS.keys() & set(inspector.get_sequence_names())
    rights = [(f"TABLE {name}", TABLE_RIGHTS[name]) for name in sorted(tables)]
    rights += [(f"SEQUENCE {name}", _SEQUENCE_RIGHTS[name]) for name in sorted(sequences)]
    for target, right in rights:
        statements.append(f"REVOKE ALL ON {target} FROM {ROLE}")
        statements.append(f"GRANT {right} ON {target} TO {ROLE}")
    for statement in statements:
        connection.execute(text(statement))
    return len(tables)


def _reject_inherited_rights(connection: Connection) -> None:
    """A role made in the console of Neon is a member of neon_superuser and may do anything."""
    query = text(
        "SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls"
        " OR EXISTS (SELECT 1 FROM pg_auth_members WHERE member = pg_roles.oid)"
        " FROM pg_roles WHERE rolname = :role"
    )
    if connection.scalar(query, {"role": ROLE}):
        raise AppRoleError(
            f"{ROLE} hat mehr Rechte als vorgesehen, zum Beispiel weil die Rolle in der Konsole"
            " von Neon angelegt wurde. Bitte dort löschen und 'fundstelle db app-role' ausführen"
        )
