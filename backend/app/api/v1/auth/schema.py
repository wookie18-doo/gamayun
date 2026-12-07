from pydantic import BaseModel, ConfigDict


class TelegramLoginRequest(BaseModel):
    """Represents a Telegram Login Widget payload."""

    model_config = ConfigDict(extra="allow")

    id: int
    auth_date: int
    hash: str
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None

    def to_check_data(self) -> dict[str, str]:
        """
        Flatten the payload to the string fields Telegram signed.

        :return: field names with string values, unset fields left out.
        """
        return {
            key: str(value) for key, value in self.model_dump(exclude_none=True).items()
        }
