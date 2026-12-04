"""SQLAlchemy database engine, tenant scoping, and schema compatibility helpers."""

from contextlib import contextmanager
from contextvars import ContextVar, Token

from sqlalchemy import ForeignKeyConstraint, MetaData, create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.schema import CreateTable
from sqlalchemy.orm import Session, declarative_base, sessionmaker, with_loader_criteria

from app.config import get_settings

settings = get_settings()

connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    future=True,
    pool_pre_ping=True,
)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()
_tenant_owner_id: ContextVar[int | None] = ContextVar("tenant_owner_id", default=None)


def set_tenant_owner(owner_id: int) -> Token:
    return _tenant_owner_id.set(owner_id)


def reset_tenant_owner(token: Token) -> None:
    _tenant_owner_id.reset(token)


def current_tenant_owner_id() -> int | None:
    return _tenant_owner_id.get()


@contextmanager
def tenant_scope(owner_id: int):
    token = set_tenant_owner(owner_id)
    try:
        yield
    finally:
        reset_tenant_owner(token)


@event.listens_for(Session, "do_orm_execute")
def _scope_tenant_queries(execute_state):
    owner_id = _tenant_owner_id.get()
    if owner_id is None or execute_state.execution_options.get("skip_tenant_filter"):
        return
    if execute_state.is_orm_statement:
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                __import__("app.models", fromlist=["TenantScoped"]).TenantScoped,
                lambda model: model.owner_id == owner_id,
                include_aliases=True,
            )
        )


@event.listens_for(Session, "before_flush")
def _assign_tenant_owner(session, _flush_context, _instances):
    owner_id = _tenant_owner_id.get()
    tenant_rows = [obj for obj in session.new if getattr(type(obj), "__tenant_scoped__", False)]
    unassigned_rows = [obj for obj in tenant_rows if obj.owner_id is None]
    if unassigned_rows and owner_id is None:
        owner_ids = session.query(__import__("app.models", fromlist=["BusinessOwner"]).BusinessOwner.id).all()
        if len(owner_ids) == 1:
            owner_id = owner_ids[0][0]
        else:
            raise RuntimeError("Tenant context is required to create business data.")

    for obj in tenant_rows:
        if obj.owner_id is None:
            obj.owner_id = owner_id
        elif owner_id is not None and obj.owner_id != owner_id:
            raise RuntimeError("Business data cannot be assigned to another owner.")

    if owner_id is not None:
        for obj in session.dirty:
            if getattr(type(obj), "__tenant_scoped__", False):
                history = inspect(obj).attrs.owner_id.history
                if history.has_changes() and obj.owner_id != owner_id:
                    raise RuntimeError("Business data ownership cannot be changed.")


def ensure_invoice_whatsapp_columns(bind: Engine) -> None:
    """Add invoice delivery metadata absent from older databases without replacing rows."""
    inspector = inspect(bind)
    if not inspector.has_table("invoices"):
        return

    sent_at_type = "DATETIME" if bind.dialect.name == "sqlite" else "TIMESTAMP"
    columns = {
        "whatsapp_status": "VARCHAR(30) NOT NULL DEFAULT 'Not Sent'",
        "whatsapp_message_id": "VARCHAR(120)",
        "whatsapp_sent_to": "VARCHAR(40)",
        "whatsapp_sent_at": sent_at_type,
        "whatsapp_error": "TEXT",
    }
    existing = {column["name"] for column in inspector.get_columns("invoices")}
    missing = {name: definition for name, definition in columns.items() if name not in existing}
    if not missing:
        return

    with bind.begin() as connection:
        for name, definition in missing.items():
            connection.execute(text(f"ALTER TABLE invoices ADD COLUMN {name} {definition}"))


def ensure_owner_identity_columns(bind: Engine) -> None:
    """Upgrade existing owner rows while preserving their accounts and business records."""
    inspector = inspect(bind)
    if not inspector.has_table("business_owners"):
        return

    columns = {
        "phone_number": "VARCHAR(40)",
        "business_name": "VARCHAR(160) NOT NULL DEFAULT 'RK Fashion World'",
        "owner_code": "VARCHAR(40)",
        "business_id": "VARCHAR(40)",
        "is_email_verified": "BOOLEAN NOT NULL DEFAULT TRUE",
    }
    existing = {column["name"] for column in inspector.get_columns("business_owners")}
    with bind.begin() as connection:
        for name, definition in columns.items():
            if name not in existing:
                connection.execute(text(f"ALTER TABLE business_owners ADD COLUMN {name} {definition}"))

        owners = connection.execute(
            text("SELECT id, owner_code, business_id FROM business_owners ORDER BY id")
        ).mappings()
        for owner in owners:
            owner_id = owner["id"]
            values = {}
            if not owner["owner_code"]:
                values["owner_code"] = f"OWN-{owner_id:08d}"
            if not owner["business_id"]:
                values["business_id"] = f"BIZ-{owner_id:08d}"
            if values:
                connection.execute(
                    text(
                        "UPDATE business_owners SET owner_code = COALESCE(owner_code, :owner_code), "
                        "business_id = COALESCE(business_id, :business_id) WHERE id = :owner_id"
                    ),
                    {
                        "owner_code": values.get("owner_code"),
                        "business_id": values.get("business_id"),
                        "owner_id": owner_id,
                    },
                )

        connection.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS ix_business_owners_owner_code ON business_owners (owner_code)")
        )
        connection.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS ix_business_owners_business_id ON business_owners (business_id)")
        )


def ensure_tenant_columns(bind: Engine) -> None:
    """Add tenant keys to business tables created before multi-owner support."""
    inspector = inspect(bind)
    tenant_tables = [
        mapper.local_table
        for mapper in Base.registry.mappers
        if getattr(mapper.class_, "__tenant_scoped__", False)
    ]
    for table in tenant_tables:
        if inspector.has_table(table.name):
            columns = {column["name"] for column in inspector.get_columns(table.name)}
            if "owner_id" not in columns:
                with bind.begin() as connection:
                    connection.execute(text(f"ALTER TABLE {table.name} ADD COLUMN owner_id INTEGER"))


def ensure_owner_scoped_catalog_uniques(bind: Engine) -> None:
    """Replace legacy global category/collection names with per-owner uniqueness on SQLite."""
    if bind.dialect.name != "sqlite":
        return

    tables = {
        "categories": {"name", "slug"},
        "collections": {"name"},
    }
    inspector = inspect(bind)
    rebuild = []
    for table_name, scoped_names in tables.items():
        if not inspector.has_table(table_name):
            continue
        unique_columns = {
            tuple(constraint["column_names"])
            for constraint in inspector.get_unique_constraints(table_name)
        }
        with bind.connect() as connection:
            indexes = connection.exec_driver_sql(f"PRAGMA index_list('{table_name}')").mappings()
            for index in indexes:
                if index["unique"]:
                    index_name = index["name"].replace("'", "''")
                    columns = connection.exec_driver_sql(
                        f"PRAGMA index_info('{index_name}')"
                    ).mappings()
                    unique_columns.add(tuple(column["name"] for column in columns))
        if any(columns in unique_columns for columns in ((name,) for name in scoped_names)):
            rebuild.append(table_name)

    if not rebuild:
        return

    with bind.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
        try:
            with connection.begin():
                for table_name in rebuild:
                    old_table = Base.metadata.tables[table_name]
                    temp_table = old_table.to_metadata(MetaData(), name=f"{table_name}_tenant_migration")
                    for constraint in tuple(temp_table.constraints):
                        if isinstance(constraint, ForeignKeyConstraint):
                            temp_table.constraints.remove(constraint)
                    connection.execute(CreateTable(temp_table))
                    columns = [column.name for column in old_table.columns]
                    column_list = ", ".join(columns)
                    connection.execute(
                        text(
                            f"INSERT INTO {temp_table.name} ({column_list}) "
                            f"SELECT {column_list} FROM {table_name}"
                        )
                    )
                    connection.exec_driver_sql(f"DROP TABLE {table_name}")
                    connection.exec_driver_sql(
                        f"ALTER TABLE {temp_table.name} RENAME TO {table_name}"
                    )
                    for index in old_table.indexes:
                        index.create(bind=connection, checkfirst=True)
        finally:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()


def backfill_legacy_tenant_data(bind: Engine) -> None:
    """Assign pre-existing shared rows to the first established owner."""
    inspector = inspect(bind)
    if not inspector.has_table("business_owners"):
        return
    tenant_tables = [
        mapper.local_table
        for mapper in Base.registry.mappers
        if getattr(mapper.class_, "__tenant_scoped__", False)
        and inspector.has_table(mapper.local_table.name)
        and "owner_id" in mapper.local_table.c
    ]
    with bind.begin() as connection:
        owner_id = connection.execute(
            text("SELECT id FROM business_owners ORDER BY id LIMIT 1")
        ).scalar_one_or_none()
        if owner_id is None:
            return
        for table in tenant_tables:
            connection.execute(
                table.update().where(table.c.owner_id.is_(None)).values(owner_id=owner_id)
            )


def assign_unowned_tenant_records(db: Session, owner_id: int) -> None:
    """Keep pre-tenant business records with the original owner during upgrade."""
    connection = db.connection()
    for mapper in Base.registry.mappers:
        if not getattr(mapper.class_, "__tenant_scoped__", False):
            continue
        table = mapper.local_table
        if "owner_id" in table.c:
            connection.execute(
                table.update().where(table.c.owner_id.is_(None)).values(owner_id=owner_id)
            )
    db.expire_all()


def get_db():
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
