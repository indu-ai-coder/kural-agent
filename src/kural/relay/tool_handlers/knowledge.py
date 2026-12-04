"""search_knowledge → Retriever (T06); emits the `citations` event for the screen."""

from __future__ import annotations

from typing import Any

from kural.relay.retriever import Retriever
from kural.relay.tool_handlers.ids import service_id
from kural.relay.tools import TurnContext
from kural.shared.models import CitationItem, CitationsMsg, SearchKnowledgeArgs


class KnowledgeHandler:
    name = "search_knowledge"
    args_model = SearchKnowledgeArgs

    def __init__(self, retriever: Retriever) -> None:
        self.retriever = retriever

    async def run(self, args: SearchKnowledgeArgs, ctx: TurnContext) -> dict[str, Any]:
        outcome = await self.retriever.search(
            args.query_original,
            args.query_en or args.query_original,
            service_id(args.service_id),
            list(args.source_types) if args.source_types else None,
        )
        result = outcome.result
        ctx.retrieval = dict(outcome.timings)
        if ctx.metrics is not None:  # T13: embed/knn/total per turn (several searches add up)
            ctx.metrics.add_retrieval(outcome.timings)
        ctx.citations += [i.chunk_id for i in result.results if i.chunk_id not in ctx.citations]
        if ctx.emit is not None and result.results:
            await ctx.emit(
                CitationsMsg(turn_id=ctx.turn, items=[citation(i) for i in result.results])
            )
        return result.model_dump(exclude_none=True)


def citation(item: Any) -> CitationItem:
    """Screen citation for one returned chunk."""
    doc_id = item.chunk_id.split("#")[0]
    return CitationItem(
        chunk_id=item.chunk_id,
        doc_id=doc_id,
        source_type=item.source_type,
        title=item.title,
        lang=item.lang,
        snippet=item.snippet,
        uri=f"kb://{item.source_type}/{doc_id}",
    )
