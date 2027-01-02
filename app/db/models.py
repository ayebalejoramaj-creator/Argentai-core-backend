# Import every database model so SQLAlchemy registers
# all tables in the shared Base.metadata.

from app.approvals.models import ApprovalRecord
from app.assistant.memory_models import AssistantConversation, AssistantMessage
from app.goals.models import CapitalMovement, GoalEvaluation, IncomeGoal
from app.journal.models import Trade, TradeDecision, TradeEvent
from app.knowledge.models import KnowledgeDocument, KnowledgeSource
from app.market_data.models import MarketDataRecord
from app.memory.models import MemoryRecord
from app.news.models import EconomicEvent, NewsArticle
from app.risk.account_models import AccountSettings

__all__ = [
    "AccountSettings",
    "ApprovalRecord",
    "AssistantConversation",
    "AssistantMessage",
    "CapitalMovement",
    "EconomicEvent",
    "GoalEvaluation",
    "IncomeGoal",
    "KnowledgeDocument",
    "KnowledgeSource",
    "MarketDataRecord",
    "MemoryRecord",
    "NewsArticle",
    "Trade",
    "TradeDecision",
    "TradeEvent",
]
