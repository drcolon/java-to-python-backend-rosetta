from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# =====================================================================
# JAVA COMPARISON: ENUMS
# In Python, Enums inherit from `enum.Enum` (or `enum.StrEnum` in 3.11+).
# Unlike Java enums which are full classes that can have methods/fields,
# Python enums are simpler but highly dynamic. Here we use standard StrEnum-like
# behavior by combining str and Enum, allowing easy JSON serialization.
# =====================================================================
class UserTier(str, Enum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


# =====================================================================
# JAVA COMPARISON: POJOs / Records vs Pydantic
# In Java, you'd use Lombok `@Data` or Java 14+ `record` for data transfer objects (DTOs).
# Pydantic `BaseModel` replaces them, but with a massive advantage:
# It performs RUNTIME validation and serialization out-of-the-box.
# Pydantic is compiled in Rust, making it extremely fast.
# =====================================================================
class UserPreferences(BaseModel):
    # Field validation is declarative. Equivalent to Jakarta Bean Validation (@NotNull, etc.)
    language: str = Field(default="en", max_length=10)
    tone: str = Field(default="professional", max_length=50)


class UserProfile(BaseModel):
    # Type hints (str, UserTier) are used by Pydantic to coerce types at runtime.
    # E.g., if you pass "free" as a string to user_id, Pydantic parses it.
    id: str = Field(..., description="Unique user identifier")
    name: str = Field(..., min_length=2, max_length=100)
    tier: UserTier = Field(default=UserTier.FREE)
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ExternalSignals(BaseModel):
    source: str
    # Dict[str, Any] is Python's Map<String, Object>.
    # Python uses native dictionary literals `{}` which are extremely ergonomic.
    trending_topics: list[str] = Field(default_factory=list)
    fetched_at: datetime = Field(default_factory=datetime.utcnow)


class EnrichedContext(BaseModel):
    user_id: str
    profile: UserProfile
    signals: ExternalSignals
    generated_at: datetime = Field(default_factory=datetime.utcnow)
    cache_hit: bool = False
