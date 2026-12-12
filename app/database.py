from sqlalchemy import String, Text, URL, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.models import Item, ItemInput


class Base(DeclarativeBase):
    pass


class ItemRow(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)

    def to_item(self) -> Item:
        return Item(id=self.id, name=self.name, description=self.description)


class DatabaseItemRepository:
    def __init__(self, url: str | URL) -> None:
        self.sessions = sessionmaker(create_engine(url, pool_pre_ping=True))

    def check_ready(self) -> None:
        with self.sessions() as session:
            session.execute(select(ItemRow.id).limit(1))

    def list(self) -> list[Item]:
        with self.sessions() as session:
            rows = session.scalars(select(ItemRow).order_by(ItemRow.id))
            return [row.to_item() for row in rows]

    def get(self, item_id: int) -> Item | None:
        with self.sessions() as session:
            row = session.get(ItemRow, item_id)
            return row.to_item() if row is not None else None

    def create(self, data: ItemInput) -> Item:
        with self.sessions.begin() as session:
            row = ItemRow(**data.model_dump())
            session.add(row)
            session.flush()
            return row.to_item()

    def update(self, item_id: int, data: ItemInput) -> Item | None:
        with self.sessions.begin() as session:
            row = session.get(ItemRow, item_id, with_for_update=True)
            if row is None:
                return None
            row.name = data.name
            row.description = data.description
            return row.to_item()

    def delete(self, item_id: int) -> bool:
        with self.sessions.begin() as session:
            row = session.get(ItemRow, item_id, with_for_update=True)
            if row is None:
                return False
            session.delete(row)
            return True
