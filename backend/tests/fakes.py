"""Shared test doubles."""

import hashlib
import hmac
import json
import math
import re
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Sequence
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.libs.storage.errors import StorageNotFoundError


class FakeJobDispatcher:
    """JobDispatcher that records calls instead of enqueuing."""

    def __init__(self) -> None:
        """Create an empty recorder."""
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    async def dispatch(self, name: str, *args: Any, **kwargs: Any) -> None:
        """
        Record a dispatch call.

        :param name: job name.
        :param args: positional job arguments.
        :param kwargs: keyword job arguments.
        """
        self.calls.append((name, args, kwargs))


class FakeRedis:
    """In-memory stand-in for the counter part of ``RedisService``."""

    def __init__(self) -> None:
        """Create an empty store."""
        self.counters: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """
        Increment a counter, remembering the ttl set on the first hit.

        :param key: counter key.
        :param ttl_seconds: ttl applied when the counter is created.
        :return: the counter value after the increment.
        """
        self.counters[key] = self.counters.get(key, 0) + 1
        if key not in self.ttls:
            self.ttls[key] = ttl_seconds
        return self.counters[key]


class FakeLinkStore:
    """In-memory stand-in for the key/value part of ``RedisService``."""

    def __init__(self) -> None:
        """Create an empty store."""
        self.values: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    async def get_value(self, key: str) -> str | None:
        """
        Read a value.

        :param key: key to read.
        :return: stored value, if any.
        """
        return self.values.get(key)

    async def set_with_ttl(self, key: str, value: str, ttl_seconds: int) -> None:
        """
        Store a value, remembering its ttl.

        :param key: key to write.
        :param value: value to store.
        :param ttl_seconds: lifetime requested by the caller.
        """
        self.values[key] = value
        self.ttls[key] = ttl_seconds

    async def delete_value(self, key: str) -> None:
        """
        Remove a key.

        :param key: key to remove.
        """
        self.values.pop(key, None)
        self.ttls.pop(key, None)


class FakeRedisService(FakeRedis, FakeLinkStore):
    """Counters and key/value storage in one fake, like ``RedisService``."""

    def __init__(self) -> None:
        """Create empty stores."""
        FakeRedis.__init__(self)
        FakeLinkStore.__init__(self)


def sign_telegram_login(data: dict[str, str], bot_token: str) -> dict[str, str]:
    """
    Add a valid Telegram Login Widget ``hash`` to the fields.

    :param data: widget fields without ``hash``.
    :param bot_token: bot token to sign with.
    :return: the fields plus ``hash``.
    """
    check = "\n".join(f"{key}={value}" for key, value in sorted(data.items()))
    secret = hashlib.sha256(bot_token.encode()).digest()
    digest = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return {**data, "hash": digest}


class FakeLLM:
    """LLMClient with canned answers per purpose or a handler callable."""

    def __init__(
        self,
        responses: dict[str, Sequence[Any]] | None = None,
        handler: Callable[[dict[str, Any]], Any] | None = None,
    ) -> None:
        """
        Create the fake.

        :param responses: queued answers by purpose.
        :param handler: called with the recorded call when no answer is queued.
        """
        self.queues: defaultdict[str, deque[Any]] = defaultdict(deque)
        for purpose, items in (responses or {}).items():
            self.queues[purpose].extend(items)
        self.handler = handler
        self.calls: list[dict[str, Any]] = []

    def queue(self, purpose: str, *items: Any) -> None:
        """
        Queue answers for a purpose.

        :param purpose: call purpose.
        :param items: model instance, dict, JSON string, text or exception.
        """
        self.queues[purpose].extend(items)

    def _next(self, call: dict[str, Any]) -> Any:
        """
        Pick the answer for a recorded call.

        :param call: recorded call.
        :return: canned answer; exceptions are raised.
        """
        self.calls.append(call)
        queue = self.queues[call["purpose"]]
        if queue:
            item = queue.popleft()
        elif self.handler is not None:
            item = self.handler(call)
        else:
            raise AssertionError(f"no canned answer for {call['purpose']!r}")
        if isinstance(item, BaseException):
            raise item
        return item

    async def complete_json[T: BaseModel](
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema: type[T],
        images: Sequence[bytes] = (),
        purpose: str,
        family_id: UUID | None = None,
        ref_id: UUID | None = None,
    ) -> T:
        """
        Return the next canned answer validated against the schema.

        :param model: model name.
        :param system: system prompt.
        :param user: user prompt.
        :param schema: expected answer model.
        :param images: attached images.
        :param purpose: call purpose.
        :param family_id: family the call is made for.
        :param ref_id: entity the call is about.
        :return: validated answer.
        """
        item = self._next(
            {
                "kind": "json",
                "model": model,
                "system": system,
                "user": user,
                "schema": schema,
                "images": list(images),
                "purpose": purpose,
                "family_id": family_id,
                "ref_id": ref_id,
            },
        )
        if isinstance(item, schema):
            return item
        if isinstance(item, BaseModel):
            item = item.model_dump()
        if isinstance(item, dict):
            item = json.dumps(item)
        return schema.model_validate_json(item)

    async def complete_text(
        self,
        *,
        model: str,
        system: str,
        user: str,
        images: Sequence[bytes] = (),
        purpose: str,
        family_id: UUID | None = None,
        ref_id: UUID | None = None,
    ) -> str:
        """
        Return the next canned text answer.

        :param model: model name.
        :param system: system prompt.
        :param user: user prompt.
        :param images: attached images.
        :param purpose: call purpose.
        :param family_id: family the call is made for.
        :param ref_id: entity the call is about.
        :return: canned text.
        """
        return str(
            self._next(
                {
                    "kind": "text",
                    "model": model,
                    "system": system,
                    "user": user,
                    "images": list(images),
                    "purpose": purpose,
                    "family_id": family_id,
                    "ref_id": ref_id,
                },
            ),
        )


class FakeEmbedder:
    """Embedder producing deterministic unit vectors from text hashes."""

    def __init__(self, dim: int = 8, model: str = "fake-embedding") -> None:
        """
        Create the fake.

        :param dim: vector dimensionality.
        :param model: reported model name.
        """
        self._dim = dim
        self._model = model
        self.calls: list[list[str]] = []

    @property
    def model(self) -> str:
        """Embedding model name."""
        return self._model

    @property
    def dim(self) -> int:
        """Vector dimensionality."""
        return self._dim

    def vector(self, text: str) -> list[float]:
        """
        Build the vector for a text.

        :param text: text to embed.
        :return: normalized vector of ``dim`` floats.
        """
        raw: list[float] = []
        counter = 0
        while len(raw) < self._dim:
            digest = hashlib.sha256(f"{text}\n{counter}".encode()).digest()
            raw.extend((byte - 127.5) / 127.5 for byte in digest)
            counter += 1
        raw = raw[: self._dim]
        norm = math.sqrt(sum(value * value for value in raw)) or 1.0
        return [value / norm for value in raw]

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """
        Embed texts deterministically.

        :param texts: texts to embed.
        :return: one vector per text.
        """
        self.calls.append(list(texts))
        return [self.vector(text) for text in texts]


class FakeStorage:
    """Dict-based Storage."""

    def __init__(self) -> None:
        """Create an empty storage."""
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """
        Store an object.

        :param key: object key.
        :param data: object content.
        :param content_type: MIME type.
        """
        self.objects[key] = data
        self.content_types[key] = content_type

    async def get(self, key: str) -> bytes:
        """
        Read an object.

        :param key: object key.
        :raises StorageNotFoundError: if the key is missing.
        :return: object content.
        """
        try:
            return self.objects[key]
        except KeyError as exc:
            raise StorageNotFoundError(key) from exc

    async def delete(self, key: str) -> None:
        """
        Remove an object if present.

        :param key: object key.
        """
        self.objects.pop(key, None)
        self.content_types.pop(key, None)

    async def exists(self, key: str) -> bool:
        """
        Check whether an object exists.

        :param key: object key.
        :return: True if stored.
        """
        return key in self.objects

    async def presign(self, key: str, expires_s: int) -> str:
        """
        Build a fake link.

        :param key: object key.
        :param expires_s: link lifetime in seconds.
        :return: fake URL.
        """
        return f"fake://{key}?expires={expires_s}"


class FakePdfRenderer:
    """PdfRenderer returning preset page images."""

    def __init__(self, pages: list[bytes] | None = None) -> None:
        """
        Create the fake.

        :param pages: images returned for every render call.
        """
        self.pages = pages if pages is not None else [b"page-1"]
        self.calls: list[tuple[bytes, int]] = []

    async def render(self, pdf_bytes: bytes, dpi: int = 200) -> list[bytes]:
        """
        Record the call and return the preset pages.

        :param pdf_bytes: PDF content.
        :param dpi: requested resolution.
        :return: preset page images.
        """
        self.calls.append((pdf_bytes, dpi))
        return list(self.pages)


class FakeTranslator:
    """Translator that prefixes the language and upper-cases unprotected text."""

    def __init__(self, error: Exception | None = None) -> None:
        """
        Create the fake.

        :param error: raised by every call when set.
        """
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def translate(
        self,
        texts: Sequence[str],
        *,
        source_lang: str,
        target_lang: str,
        glossary_id: str | None = None,
        ignore_tags: Sequence[str] = (),
    ) -> list[str]:
        """
        Record the call and return deterministic translations.

        :param texts: texts to translate.
        :param source_lang: source language.
        :param target_lang: target language.
        :param glossary_id: glossary id.
        :param ignore_tags: tags whose content stays as it is.
        :return: ``[<target>]`` plus the text, upper-cased outside ignore tags.
        """
        self.calls.append(
            {
                "texts": list(texts),
                "source_lang": source_lang,
                "target_lang": target_lang,
                "glossary_id": glossary_id,
                "ignore_tags": list(ignore_tags),
            }
        )
        if self.error is not None:
            raise self.error
        tags = "|".join(re.escape(tag) for tag in ignore_tags)
        pattern = re.compile(rf"(<(?:{tags})>.*?</(?:{tags})>)", re.DOTALL)
        result = []
        for text in texts:
            pieces = pattern.split(text) if tags else [text]
            body = "".join(
                piece if index % 2 else piece.upper()
                for index, piece in enumerate(pieces)
            )
            result.append(f"[{target_lang}]{body}")
        return result


class FakeWeekNotifier:
    """WeekNotifier that records the events it is told about."""

    def __init__(self) -> None:
        """Create an empty recorder."""
        self.events: list[tuple[str, UUID]] = []

    async def draft_ready(self, week_id: UUID) -> None:
        """
        Record that a draft is ready.

        :param week_id: draft week.
        """
        self.events.append(("draft_ready", week_id))

    async def week_sent(self, week_id: UUID) -> None:
        """
        Record that a week was sent.

        :param week_id: sent week.
        """
        self.events.append(("week_sent", week_id))

    async def week_closed(self, week_id: UUID) -> None:
        """
        Record that a week was closed.

        :param week_id: closed week.
        """
        self.events.append(("week_closed", week_id))


class FakeReviewNotifier:
    """ReviewNotifier that records the events it is told about."""

    def __init__(self) -> None:
        """Create an empty recorder."""
        self.events: list[tuple[str, Any]] = []

    async def awaiting_review(self, submission_id: UUID) -> None:
        """
        Record that a submission waits for the parents.

        :param submission_id: the submission.
        """
        self.events.append(("awaiting", submission_id))

    async def result_ready(self, assignment_ids: Sequence[UUID]) -> None:
        """
        Record that results are ready for the child.

        :param assignment_ids: decided tasks.
        """
        self.events.append(("result", list(assignment_ids)))


class FakeLexicon:
    """Lexicon over a fixed set of word forms and lemmas."""

    def __init__(
        self,
        language: str = "ru",
        words: Sequence[str] = (),
        forms: dict[str, Sequence[str]] | None = None,
    ) -> None:
        """
        Create the lexicon.

        :param language: language code.
        :param words: initial-form words the lexicon knows.
        :param forms: extra ``{form: lemmas}`` entries.
        """
        self.language = language
        self.words = set(words)
        self.forms = {key: set(value) for key, value in (forms or {}).items()}

    async def is_word(self, form: str) -> bool:
        """
        Tell whether the form is known.

        :param form: lowercase word.
        :return: True if known.
        """
        return form in self.words or form in self.forms

    async def lemmas(self, form: str) -> set[str]:
        """
        Find the lemmas of a form.

        :param form: lowercase word.
        :return: lemmas.
        """
        found = set(self.forms.get(form, ()))
        if form in self.words:
            found.add(form)
        return found

    async def is_initial_form(self, word: str) -> bool:
        """
        Tell whether the word is a known initial form.

        :param word: lowercase word.
        :return: True for a dictionary form.
        """
        return word in self.words

    async def words_from_letters(self, letters: str, min_length: int) -> set[str]:
        """
        List the known words that can be built from the letters.

        :param letters: available letters.
        :param min_length: shortest word.
        :return: matching words.
        """
        have = Counter(letters)
        return {
            word
            for word in self.words
            if len(word) >= min_length and not (Counter(word) - have)
        }


class FakeLexiconRegistry:
    """LexiconRegistry that hands out one fake lexicon for every language."""

    def __init__(self, lexicon: FakeLexicon) -> None:
        """
        Create the registry.

        :param lexicon: lexicon returned for any language.
        """
        self.lexicon = lexicon

    def get(self, language: Any) -> FakeLexicon:
        """
        Return the lexicon.

        :param language: ignored.
        :return: the fake lexicon.
        """
        return self.lexicon


class StaticSessionFactory:
    """Session factory that always yields one session and never closes it."""

    def __init__(self, session: Any) -> None:
        """
        Create the factory.

        :param session: the session to hand out.
        """
        self._session = session

    def __call__(self) -> "StaticSessionFactory":
        """
        Open a "new" session context.

        :return: the factory itself, usable as an async context manager.
        """
        return self

    async def __aenter__(self) -> Any:
        """
        Enter the context.

        :return: the shared session.
        """
        return self._session

    async def __aexit__(self, *exc_info: object) -> None:
        """
        Leave the context without closing anything.

        :param exc_info: ignored.
        """
        return None
