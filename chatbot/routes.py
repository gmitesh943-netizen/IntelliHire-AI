"""
AI Chatbot Routes — handles session management and AJAX message exchange.
"""
from __future__ import annotations

import logging

from flask import (
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from auth.decorators import login_required
from chatbot import chatbot_bp
from chatbot.service import (
    append_message,
    build_candidate_context,
    build_hr_context,
    create_session,
    delete_session,
    get_chat_response,
    get_session_history,
)
from database.models import ChatSession, Resume, User
from security import sanitize_text, valid_choice

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@chatbot_bp.route("/", methods=["GET"])
@login_required
def index():
    """Chatbot home — list user's sessions and allow new session creation."""
    user_id = g.current_user.id
    sessions = (
        ChatSession.query.filter_by(user_id=user_id)
        .order_by(ChatSession.updated_at.desc())
        .all()
    )
    return render_template(
        "chatbot/index.html",
        page_title="AI Assistant",
        sessions=sessions,
        role=g.current_user.role,
    )


@chatbot_bp.route("/new", methods=["POST"])
@login_required
def new_session():
    """Create a new chat session and redirect to it."""
    user_id = g.current_user.id
    persona = valid_choice(request.form.get("persona", "candidate"), {"candidate", "hr"}, "candidate")
    # Only admins can use the HR persona
    if g.current_user.role != "admin" and persona == "hr":
        persona = "candidate"

    chat_session = create_session(user_id=user_id, persona=persona)
    return redirect(url_for("chatbot.chat_view", session_id=chat_session.id))


@chatbot_bp.route("/<int:session_id>", methods=["GET"])
@login_required
def chat_view(session_id: int):
    """Render the chat UI for an existing session."""
    user_id = g.current_user.id
    chat_session = ChatSession.query.filter_by(id=session_id, user_id=user_id).first_or_404()
    history = get_session_history(session_id)
    all_sessions = (
        ChatSession.query.filter_by(user_id=user_id)
        .order_by(ChatSession.updated_at.desc())
        .all()
    )
    return render_template(
        "chatbot/chat.html",
        page_title="AI Chat",
        chat_session=chat_session,
        history=history,
        sessions=all_sessions,
        role=g.current_user.role,
    )


@chatbot_bp.route("/<int:session_id>/send", methods=["POST"])
@login_required
def send_message(session_id: int):
    """AJAX endpoint — receive a user message, generate AI reply, persist both."""
    user_id = g.current_user.id
    chat_session = ChatSession.query.filter_by(id=session_id, user_id=user_id).first_or_404()

    data = request.get_json(silent=True) or {}
    user_message = sanitize_text(data.get("message"), max_length=4000, allow_newlines=True, collapse_whitespace=False)

    if not user_message:
        return jsonify({"error": "Empty message"}), 400

    # Build contextual data for the AI
    context = ""
    try:
        if chat_session.persona == "candidate":
            user_obj = User.query.get(user_id)
            resume = (
                Resume.query.filter_by(user_id=user_id)
                .order_by(Resume.uploaded_at.desc())
                .first()
            )
            context = build_candidate_context(user_obj, resume)
        else:
            from database.models import CandidateScore
            total = Resume.query.count()
            shortlisted = CandidateScore.query.filter(
                CandidateScore.verdict.ilike("%shortlisted%")
            ).count()
            context = build_hr_context(total, shortlisted)
    except Exception as exc:
        logger.warning("Context build failed: %s", exc)

    # Retrieve history and generate AI reply
    history = get_session_history(session_id)
    reply = get_chat_response(
        messages_history=history,
        user_message=user_message,
        persona=chat_session.persona,
        context=context,
    )

    # Persist both turns
    append_message(session_id, "user", user_message)
    append_message(session_id, "assistant", reply)

    return jsonify({"reply": reply})


@chatbot_bp.route("/<int:session_id>/delete", methods=["POST"])
@login_required
def delete_chat_session(session_id: int):
    """Delete a chat session (owner only)."""
    user_id = g.current_user.id
    success = delete_session(session_id, user_id)
    if not success:
        abort(404)
    return redirect(url_for("chatbot.index"))


@chatbot_bp.route("/<int:session_id>/history", methods=["GET"])
@login_required
def history_api(session_id: int):
    """Return full chat history as JSON (used for UI refresh)."""
    user_id = g.current_user.id
    ChatSession.query.filter_by(id=session_id, user_id=user_id).first_or_404()
    history = get_session_history(session_id)
    return jsonify({"messages": history})
