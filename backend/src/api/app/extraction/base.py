from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Protocol, runtime_checkable

from api.app.extraction.errors import (
    AuthRequiredError,
    ExtractionError,
    NotFoundError,
    NotSupportedError,
)
from api.app.extraction.models import ExtractionContext, ExtractionResult

logger = logging.getLogger(__name__)


@runtime_checkable
class ExtractionStrategy(Protocol):
    """One concrete way to turn a URL into an ExtractionResult.

    Strategies for the same platform should be *independent* — a change at
    the platform ideally breaks one strategy at a time, not all of them.
    """

    name: str

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult: ...


class PlatformExtractor(ABC):
    """Groups all strategies for a single platform behind one interface.

    Subclasses declare the platform name and URL recognition. The default
    ``extract`` walks ``strategies`` in order, returning the first success
    and only surfacing certain terminal errors (auth, not-found) early.
    """

    platform: str
    strategies: list[ExtractionStrategy]

    @abstractmethod
    def matches(self, url: str) -> bool:
        """Return True if this extractor should handle ``url``."""

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        return await self._run_strategies(self.strategies, ctx)

    async def _run_strategies(
        self,
        strategies: list[ExtractionStrategy],
        ctx: ExtractionContext,
    ) -> ExtractionResult:
        """Walk ``strategies`` in order, returning the first successful result.

        Exposed so subclasses can pick a different chain per URL kind (e.g.
        profile vs. post vs. story) without duplicating the fallback logic.
        """

        if not strategies:
            raise NotSupportedError(
                f"No strategies registered for platform '{self.platform}'",
            )

        last: ExtractionError | None = None
        for strategy in strategies:
            try:
                result = await strategy.extract(ctx)
            except (AuthRequiredError, NotFoundError):
                # Terminal: trying another strategy won't help.
                raise
            except ExtractionError as exc:
                logger.info(
                    "strategy %s/%s failed (%s): %s",
                    self.platform,
                    strategy.name,
                    exc.kind,
                    exc.message,
                )
                last = exc
                continue
            except Exception as exc:
                logger.exception(
                    "strategy %s/%s raised unexpectedly",
                    self.platform,
                    strategy.name,
                )
                last = ExtractionError(
                    f"unexpected failure in {strategy.name}: {exc}",
                    cause=exc,
                )
                continue

            return self._finalize(result, strategy_name=strategy.name)

        if last is not None:
            raise last
        raise ExtractionError(
            f"All strategies for '{self.platform}' exhausted with no result",
        )

    def _finalize(
        self,
        result: ExtractionResult,
        *,
        strategy_name: str,
    ) -> ExtractionResult:
        # ExtractionResult is frozen; produce a copy carrying strategy name
        # and the canonical platform in case the strategy didn't set it.
        from dataclasses import replace

        return replace(result, platform=self.platform, strategy=strategy_name)
