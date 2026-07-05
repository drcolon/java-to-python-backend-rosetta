from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# =====================================================================
# JAVA COMPARISON: JPA @Entity vs SQLAlchemy Declarative Base
# In Java, you'd use `@Entity` and `@Table` with hibernate annotations.
# In SQLAlchemy, we subclass `DeclarativeBase`.
# SQLAlchemy 2.0 uses type annotations (`Mapped[T]`) combined with `mapped_column()`
# to define table structures. This integrates beautifully with static type checkers.
# =====================================================================


class Base(DeclarativeBase):
    pass


class UserTable(Base):
    __tablename__ = "users"

    # `Mapped[str]` indicates this field is a string and cannot be None in type checking.
    # `mapped_column(primary_key=True)` specifies the database metadata.
    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    # Python enums can be mapped to database strings directly.
    tier: Mapped[str] = mapped_column(String(20), nullable=False, default="free")

    # SQLAlchemy's JSON column allows storing dictionaries directly.
    # Equivalent to using `@Convert` with a JSON AttributeConverter in JPA.
    preferences: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # __repr__ is a magic/dunder method. Similar to Java's toString() method.
    def __repr__(self) -> str:
        return f"<UserTable(id={self.id}, name={self.name}, tier={self.tier})>"
