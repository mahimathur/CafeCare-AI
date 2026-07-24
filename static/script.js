const sendBtn = document.getElementById("send-btn");
const userInput = document.getElementById("user-input");
const chatBox = document.getElementById("chat-box");
const typing = document.getElementById("typing");
const escalationBanner = document.getElementById("escalation-banner");
const micBtn = document.getElementById("mic-btn");

// 1. Send when button clicked
sendBtn.addEventListener("click", sendMessage);

// 2. Send when Enter is pressed
userInput.addEventListener("keydown", function(event) {
    if (event.key === "Enter") {
        event.preventDefault();
        sendMessage();
    }
});

// 3. Quick Reply Action Chips Handler
function sendQuickReply(text) {
    userInput.value = text;
    sendMessage();
}

// 4. Voice Input (Web Speech API)
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRecognition && micBtn) {
    const recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = false;

    micBtn.addEventListener("click", () => {
        if (micBtn.classList.contains("listening")) {
            recognition.stop();
        } else {
            recognition.start();
            micBtn.classList.add("listening");
            userInput.placeholder = "Listening...";
        }
    });

    recognition.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        userInput.value = transcript;
        micBtn.classList.remove("listening");
        userInput.placeholder = "Message Aura...";
        sendMessage();
    };

    recognition.onerror = (event) => {
        console.error("Speech recognition error:", event.error);
        micBtn.classList.remove("listening");
        userInput.placeholder = "Message Aura...";
    };

    recognition.onend = () => {
        micBtn.classList.remove("listening");
        userInput.placeholder = "Message Aura...";
    };
} else if (micBtn) {
    // Hide mic button if browser doesn't support Web Speech API
    micBtn.style.display = "none";
}

function scrollBottom() {
    chatBox.scrollTop = chatBox.scrollHeight;
}

function addUserMessage(text) {
    chatBox.innerHTML += `
        <div class="user-message">
            <div class="avatar">😊</div>
            <div class="message">
                ${text}
            </div>
        </div>
    `;
    scrollBottom();
}

// 5. Updated Bot Message Function with Metrics Badge
function addBotMessage(text, metrics = null) {
    let metricsBadgeHTML = "";
    
    if (metrics) {
        const isEscalated = metrics.escalated;
        const flagClass = isEscalated ? "flag-true" : "flag-false";
        
        metricsBadgeHTML = `
            <div class="metrics-badge">
                <span>⚙️ <b>Category:</b> ${metrics.category}</span>
                <span>⚡ <b>Latency:</b> ${metrics.latency}</span>
                <span>⚠️ <b>Escalation:</b> <span class="${flagClass}">${isEscalated ? "True" : "False"}</span></span>
            </div>
        `;
    }

    chatBox.innerHTML += `
        <div class="bot-message">
            <div class="avatar">🤖</div>
            <div class="message">
                <strong>Aura</strong>
                <div>${text}</div>
                ${metricsBadgeHTML}
            </div>
        </div>
    `;
    scrollBottom();
}

async function sendMessage() {
    const message = userInput.value.trim();

    if (message === "") return;

    addUserMessage(message);

    userInput.value = "";
    userInput.focus();

    typing.style.display = "block";
    scrollBottom();

    try {
        const response = await fetch("/chat", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                message: message
            })
        });

        const data = await response.json();

        typing.style.display = "none";

        // Extract metrics if available
        const metrics = data.metrics || {
            category: data.category || "General",
            latency: data.latency || "0.00s",
            escalated: data.escalated || false
        };

        // Display bot response with technical metrics badge
        addBotMessage(data.reply, metrics);

        // Check for escalation flag and toggle banner
        if ((data.escalated || metrics.escalated) && escalationBanner) {
            escalationBanner.style.display = "block";
        }

    } catch(error) {
        typing.style.display = "none";
        addBotMessage("⚠️ Sorry, Aura is temporarily unavailable.");
        console.error(error);
    }
}