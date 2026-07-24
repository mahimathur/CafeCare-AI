import os
import json
import time
from datetime import datetime
from flask import Flask, render_template, request, jsonify, session
from dotenv import load_dotenv
from groq import Groq
from cafe_data import CAFE_INFO
from prompts import TRIAGE_PROMPT, get_support_prompt

load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

app = Flask(__name__)
app.secret_key = "aurora-secret-key"

ESCALATION_FILE = "escalated_tickets.json"


def load_escalations():
    """Helper function to safely read escalated tickets."""
    if not os.path.exists(ESCALATION_FILE):
        return []
    try:
        with open(ESCALATION_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return []


def log_escalation_ticket(user_message, category, chat_history):
    """Helper function to log escalated chats for store managers."""
    tickets = load_escalations()
    
    ticket = {
        "id": len(tickets) + 1,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "category": category,
        "status": "Pending",
        "trigger_message": user_message,
        "recent_history": chat_history[-4:]
    }
    
    tickets.append(ticket)
    
    with open(ESCALATION_FILE, "w") as f:
        json.dump(tickets, f, indent=2)


@app.route("/")
def home():
    session["order"] = []
    session["history"] = []
    session.modified = True
    return render_template("index.html")


@app.route("/reset", methods=["POST"])
def reset_session():
    session["order"] = []
    session["history"] = []
    session.modified = True
    return jsonify({"status": "cleared", "message": "Order and history have been reset."})


@app.route("/chat", methods=["POST"])
def chat():
    start_time = time.time()
    user_message = request.json.get("message", "")

    if "history" not in session:
        session["history"] = []
    if "order" not in session:
        session["order"] = []

    message = user_message.lower()

    # Manual order management helpers
    menu = [
        "espresso", "cappuccino", "latte", "mocha", "masala tea", "green tea", 
        "veg burger", "chicken burger", "french fries", "pasta alfredo", 
        "margherita pizza", "chocolate brownie", "cheesecake"
    ]

    if any(word in message for word in ["order", "i want", "i'll have", "give me"]):
        for item in menu:
            if item in message and item not in session["order"]:
                session["order"].append(item)
                session.modified = True

    # Immediate responses for explicit cart commands
    if "my order" in message or "show order" in message:
        latency = round(time.time() - start_time, 2)
        if session["order"]:
            formatted_list = "<br>• " + "<br>• ".join([item.title() for item in session["order"]])
            reply = f"🛒 Your current order:{formatted_list}"
        else:
            reply = "Your order is empty right now."
            
        return jsonify({
            "reply": reply,
            "metrics": {
                "category": "Cart_Management",
                "latency": f"{latency}s",
                "escalated": False
            }
        })

    if "clear order" in message or "cancel order" in message or "reset order" in message:
        latency = round(time.time() - start_time, 2)
        session["order"] = []
        session.modified = True
        return jsonify({
            "reply": "✅ Your order has been cleared.",
            "metrics": {
                "category": "Cart_Management",
                "latency": f"{latency}s",
                "escalated": False
            }
        })

    if session["order"]:
        current_order_text = ", ".join([item.title() for item in session["order"]])
    else:
        current_order_text = "No items in cart."

    # ======================================================
    # PROMPT CHAIN STEP 1: TRIAGE & CLASSIFICATION
    # ======================================================
    try:
        triage_res = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": TRIAGE_PROMPT.format(user_message=user_message)}],
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        
        raw_triage_text = triage_res.choices[0].message.content
        clean_json_str = raw_triage_text.strip().removeprefix("```json").removesuffix("```").strip()
        
        triage_data = json.loads(clean_json_str)
        category = triage_data.get("category", "General")
        needs_escalation = triage_data.get("needs_escalation", False)
    except Exception as e:
        print(f"Triage parsing fallback: {e}")
        category = "General"
        needs_escalation = False

    # ======================================================
    # ESCALATION LOGIC TRIGGER
    # ======================================================
    if needs_escalation:
        print(f"[ESCALATION TRIGGERED] Category: {category} | User Msg: {user_message}")
        log_escalation_ticket(user_message, category, session.get("history", []))

    # ======================================================
    # PROMPT CHAIN STEP 2: RESPONSE GENERATION
    # ======================================================
    system_prompt = get_support_prompt(
        cafe_info=CAFE_INFO,
        current_order_text=current_order_text,
        category=category,
        needs_escalation=needs_escalation
    )

    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(session.get("history", [])[-6:])
    messages.append({"role": "user", "content": user_message})

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=messages,
            temperature=0.3,
            max_tokens=350
        )

        reply = response.choices[0].message.content

        # Update Session History
        current_history = session.get("history", [])
        current_history.append({"role": "user", "content": user_message})
        current_history.append({"role": "assistant", "content": reply})
        session["history"] = current_history[-6:]
        session.modified = True

        reply_html = reply.replace("\n", "<br>")
        latency = round(time.time() - start_time, 2)

        return jsonify({
            "reply": reply_html,
            "metrics": {
                "category": category,
                "latency": f"{latency}s",
                "escalated": needs_escalation
            }
        })

    except Exception as e:
        print(f"Error in generation: {e}")
        return jsonify({
            "reply": "Sorry, Aura is temporarily unavailable right now.",
            "metrics": {
                "category": "Error",
                "latency": "0.00s",
                "escalated": False
            }
        })


# ======================================================
# ADMIN / MANAGER DASHBOARD ROUTES
# ======================================================
@app.route("/admin")
def admin_page():
    return render_template("admin.html")


@app.route("/api/admin/tickets", methods=["GET"])
def get_admin_tickets():
    tickets = load_escalations()
    total = len(tickets)
    pending = sum(1 for t in tickets if t.get("status") == "Pending")
    resolved = sum(1 for t in tickets if t.get("status") == "Resolved")
    return jsonify({
        "tickets": tickets,
        "total": total,
        "pending": pending,
        "resolved": resolved
    })


@app.route("/api/admin/resolve", methods=["POST"])
def resolve_ticket():
    ticket_id = request.json.get("id")
    tickets = load_escalations()
    for t in tickets:
        if t.get("id") == ticket_id:
            t["status"] = "Resolved"
            break
    with open(ESCALATION_FILE, "w") as f:
        json.dump(tickets, f, indent=2)
    return jsonify({"status": "success"})


if __name__ == "__main__":
    app.run(debug=True)