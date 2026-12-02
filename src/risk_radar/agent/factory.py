"""Composition of the chat agent from services and settings."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from risk_radar.agent.agent import ChatAgent
from risk_radar.agent.composer import LLMAnswerComposer
from risk_radar.agent.planner import LLMQueryPlanner
from risk_radar.agent.registry import ToolRegistry
from risk_radar.agent.service import ChatService
from risk_radar.agent.tools import default_tools
from risk_radar.core.config import AgentSettings
from risk_radar.db.session import Database
from risk_radar.graph.base import GraphStore
from risk_radar.llm.base import StructuredOutputPort
from risk_radar.services.analytics import AnalyticsService
from risk_radar.services.incidents import IncidentService
from risk_radar.services.mitigations import MitigationService
from risk_radar.services.organizations import OrganizationService
from risk_radar.services.search import SimilarIncidentSearch


def build_chat_service(
    *,
    db: Database,
    llm: StructuredOutputPort,
    incidents: IncidentService,
    search: SimilarIncidentSearch,
    organizations: OrganizationService,
    analytics: AnalyticsService,
    graph: GraphStore,
    executor: ThreadPoolExecutor,
    settings: AgentSettings,
    mitigations: MitigationService | None = None,
) -> ChatService:
    """Wire the tool registry, planner, composer, ChatAgent and ChatService."""
    registry = ToolRegistry(
        default_tools(
            db=db,
            incidents=incidents,
            search=search,
            organizations=organizations,
            analytics=analytics,
            graph=graph,
            mitigations=mitigations,
        )
    )
    agent = ChatAgent(
        registry,
        LLMQueryPlanner(llm, registry, max_actions=settings.max_actions),
        LLMAnswerComposer(llm),
        executor=executor,
        tool_timeout_seconds=settings.tool_timeout_seconds,
        history_turns=settings.history_turns,
    )
    return ChatService(db, agent, history_turns=settings.history_turns)
