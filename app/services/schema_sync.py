import sqlalchemy as sa
from sqlalchemy import inspect, text
from app.extensions import db


def sync_missing_columns() -> int:
    """
    Safely add any newly introduced ORM columns on existing persistent databases
    (PostgreSQL / SQLite / MySQL) without dropping existing data.
    Returns count of columns added.
    """
    inspector = inspect(db.engine)
    dialect = db.engine.dialect
    bool_false = "FALSE" if dialect.name == "postgresql" else "0"
    existing_tables = set(inspector.get_table_names())
    statements = []

    for table_name, table in db.metadata.tables.items():
        if table_name not in existing_tables:
            continue
        existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
        for col in table.columns:
            if col.name in existing_cols:
                continue
            col_type_sql = col.type.compile(dialect=dialect)
            if isinstance(col.type, sa.Boolean):
                default_clause = f" DEFAULT {bool_false}"
                null_clause = " NOT NULL" if not col.nullable else ""
            elif isinstance(col.type, (sa.Integer, sa.Float)):
                default_clause = " DEFAULT 0" if not col.nullable else ""
                null_clause = " NOT NULL" if (not col.nullable and default_clause) else ""
            elif isinstance(col.type, sa.String) and not col.nullable:
                default_val = col.default.arg if (col.default and isinstance(col.default.arg, str)) else ""
                default_clause = f" DEFAULT '{default_val}'"
                null_clause = " NOT NULL"
            else:
                default_clause = ""
                null_clause = ""
            statements.append(
                f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type_sql}{null_clause}{default_clause}"
            )

    for stmt in statements:
        db.session.execute(text(stmt))
    if statements:
        db.session.commit()
    return len(statements)
