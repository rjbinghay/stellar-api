from datetime import UTC, datetime, timezone

from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.extensions import Base, db_session


class User(Base):
    __tablename__ = "users"
    query = db_session.query_property()

    id = Column(Integer, primary_key=True)
    firstname = Column(String(100), nullable=False)
    lastname = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)
    encrypted_password = Column(String(255), nullable=False)
    date_of_birth = Column(Date, nullable=False)
    biography = Column(Text, nullable=True)
    avatar_blob = Column(LargeBinary, nullable=True)
    avatar_mime_type = Column(String(100), nullable=True)
    avatar_updated_at = Column(DateTime(timezone=True), nullable=True)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    query = db_session.query_property()

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)

    user = relationship("User", backref="refresh_tokens")


class WishlistItem(Base):
    __tablename__ = "wishlist_items"
    __table_args__ = (
        UniqueConstraint("user_id", "game_id", name="uq_wishlist_user_game"),
    )
    query = db_session.query_property()

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    game_id = Column(Integer, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False)

    user = relationship("User", backref="wishlist_items")


class RawgGame(Base):
    __tablename__ = "rawg_games"
    query = db_session.query_property()

    id = Column(Integer, primary_key=True)
    rawg_id = Column(Integer, nullable=False, unique=True, index=True)
    slug = Column(String(255), nullable=True)
    name = Column(String(255), nullable=False)
    released = Column(Date, nullable=True)
    tba = Column(Boolean, nullable=False, default=False)
    background_image = Column(Text, nullable=True)
    rating = Column(Float, nullable=True)
    rating_top = Column(Integer, nullable=True)
    ratings_count = Column(Integer, nullable=True)
    reviews_text_count = Column(Integer, nullable=True)
    added = Column(Integer, nullable=True)
    metacritic = Column(Integer, nullable=True)
    playtime = Column(Integer, nullable=True)
    suggestions_count = Column(Integer, nullable=True)
    updated = Column(DateTime(timezone=True), nullable=True)
    reviews_count = Column(Integer, nullable=True)
    saturated_color = Column(String(50), nullable=True)
    dominant_color = Column(String(50), nullable=True)
    esrb_rating_json = Column(Text, nullable=True)
    added_by_status_json = Column(Text, nullable=True)
    raw_json = Column(Text, nullable=False)

    child_items = relationship(
        "RawgGameChildItem",
        back_populates="game",
        cascade="all, delete-orphan",
    )


class RawgGameChildItem(Base):
    __tablename__ = "rawg_game_child_items"
    query = db_session.query_property()

    id = Column(Integer, primary_key=True)
    game_id = Column(
        Integer,
        ForeignKey("rawg_games.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    array_name = Column(String(100), nullable=False, index=True)
    item_position = Column(Integer, nullable=False)
    raw_json = Column(Text, nullable=False)

    game = relationship("RawgGame", back_populates="child_items")


class RawgGenre(Base):
    __tablename__ = "rawg_genres"
    query = db_session.query_property()

    id = Column(Integer, primary_key=True)
    rawg_id = Column(Integer, nullable=False, unique=True, index=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(255), nullable=False)
    games_count = Column(Integer, nullable=True)
    image_background = Column(Text, nullable=True)
    raw_json = Column(Text, nullable=False)


class RawgGameDetail(Base):
    __tablename__ = "rawg_game_details"
    query = db_session.query_property()

    id = Column(Integer, primary_key=True)
    slug = Column(String(255), nullable=False)
    name = Column(String(255), nullable=False)
    name_original = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    raw_json = Column(Text, nullable=False)

# app/models.py


class UserCollectionGame(Base):
    __tablename__ = "user_collection_games"
    query = db_session.query_property()
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    game_id = Column(Integer, nullable=False)
    status = Column(String(30), nullable=False)
    created_at = Column(DateTime, default=datetime.now(
        timezone.utc), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("user_id", "game_id",
                         name="uq_user_collection_game"),
    )


class VisitTracker(Base):
    __tablename__ = "visit_trackers"
    query = db_session.query_property()

    id = Column(Integer, primary_key=True)
    ip_address = Column(String(80), nullable=False)
    country = Column(String(120), nullable=True)
    visit_count = Column(Integer, nullable=False, default=1)
    first_visited_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    last_visited_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("ip_address", name="uq_visit_tracker_ip_address"),
    )
