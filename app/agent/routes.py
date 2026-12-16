from flask import Blueprint, abort, current_app, jsonify, render_template, request
from flask_login import current_user, login_required

from ..extensions import db, limiter
from ..models import AgentConversation, AgentMessage, Candidate, Job
from ..services.access import visible_candidates, visible_jobs
from ..utils.audit import log_activity
from . import orchestrator

bp = Blueprint("agent", __name__, url_prefix="/agent")


def _conv_or_404(cid):
    c = db.session.get(AgentConversation, cid)
    if not c or c.user_id != current_user.id:  # conversations are private to their owner (even from admins)
        abort(404)
    return c


@bp.route("/")
@login_required
def index():
    convs = AgentConversation.query.filter_by(user_id=current_user.id).order_by(AgentConversation.updated_at.desc()).limit(15).all()
    active = None
    cid = request.args.get("c", type=int)
    if cid:
        active = _conv_or_404(cid)
    jobs = visible_jobs().order_by(Job.title).all()
    cands = visible_candidates().filter(Candidate.full_name.isnot(None)).order_by(Candidate.full_name).limit(200).all()
    from ..agent.llm import get_provider
    prov = get_provider(current_app.config)
    return render_template("agent/index.html", convs=convs, active=active, jobs=jobs, cands=cands,
                           mode=f"LLM provider: {prov.name}" if prov else "Local rule-based agent (no LLM configured)")


@bp.route("/api/message", methods=["POST"])
@login_required
@limiter.limit("30 per minute")
def message():
    data = request.get_json(silent=True) or {}
    text = orchestrator.clean_message(data.get("message", ""))
    if not text:
        return jsonify(error="Please type a request."), 400
    conv = None
    if data.get("conversation_id"):
        conv = _conv_or_404(int(data["conversation_id"]))
    if conv is None:
        conv = AgentConversation(user_id=current_user.id, title=text[:80], context={})
        db.session.add(conv)
        db.session.flush()
    ctx = dict(conv.context or {})
    for k in ("job_id", "candidate_id"):
        v = data.get(k)
        if v:
            try:
                ctx[k] = int(v)
            except (TypeError, ValueError):
                pass
        elif k in data:
            ctx.pop(k, None)
    db.session.add(AgentMessage(conversation_id=conv.id, role="user", content=text))
    out = orchestrator.handle_message(current_user, text, ctx)
    conv.context = out.get("context") or ctx
    db.session.add(AgentMessage(conversation_id=conv.id, role="assistant", content=out["reply"], tool_calls=out["tool_calls"],
                                payload=out.get("payload"), mode=out["mode"]))
    log_activity("assistant_query", "conversation", conv.id, text[:200])
    db.session.commit()
    return jsonify(conversation_id=conv.id, reply=out["reply"], payload=out.get("payload"), tool_calls=out["tool_calls"],
                   mode=out["mode"], context=conv.context)


@bp.route("/api/conversation/<int:cid>")
@login_required
def conversation(cid):
    c = _conv_or_404(cid)
    return jsonify(id=c.id, context=c.context, messages=[
        {"role": m.role, "content": m.content, "payload": m.payload, "tool_calls": m.tool_calls, "mode": m.mode} for m in c.messages])


@bp.route("/api/conversation/<int:cid>/delete", methods=["POST"])
@login_required
def delete_conversation(cid):
    c = _conv_or_404(cid)
    db.session.delete(c)
    db.session.commit()
    return jsonify(ok=True)
