"""Chat agent: plan -> parallel tools -> cited answer, with offline fallbacks and persistence."""

from risk_radar.agent.agent import AgentReply, ChatAgent
from risk_radar.agent.composer import LLMAnswerComposer, TemplateAnswerComposer
from risk_radar.agent.factory import build_chat_service
from risk_radar.agent.planner import HeuristicPlanner, LLMQueryPlanner
from risk_radar.agent.registry import ToolRegistry
from risk_radar.agent.schemas import ChatAnswer, PlannedAction, QueryPlan
from risk_radar.agent.service import ChatMessageView, ChatService, ChatTurn
from risk_radar.agent.tools import Evidence, Tool, ToolContext, ToolResult

__all__ = [
    "AgentReply",
    "ChatAgent",
    "ChatAnswer",
    "ChatMessageView",
    "ChatService",
    "ChatTurn",
    "Evidence",
    "HeuristicPlanner",
    "LLMAnswerComposer",
    "LLMQueryPlanner",
    "PlannedAction",
    "QueryPlan",
    "TemplateAnswerComposer",
    "Tool",
    "ToolContext",
    "ToolRegistry",
    "ToolResult",
    "build_chat_service",
]
