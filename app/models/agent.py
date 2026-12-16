from ..extensions import db
from .user import utcnow


class AgentConversation(db.Model):
    __tablename__ = "agent_conversations"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(200), default="New conversation")
    context = db.Column(db.JSON)  # {"job_id":..,"candidate_id":..}
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    messages = db.relationship("AgentMessage", cascade="all, delete-orphan", order_by="AgentMessage.id", lazy="selectin")


class AgentMessage(db.Model):
    __tablename__ = "agent_messages"
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("agent_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = db.Column(db.String(12), nullable=False)  # user | assistant
    content = db.Column(db.Text, nullable=False)
    tool_calls = db.Column(db.JSON)   # [{"tool":..,"args":..,"ok":..,"ms":..}]
    payload = db.Column(db.JSON)      # structured result for UI (tables)
    mode = db.Column(db.String(60))   # e.g. "local-rule-based" or "llm:anthropic"
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
