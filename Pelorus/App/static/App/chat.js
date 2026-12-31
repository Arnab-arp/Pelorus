// App/static/App/chat.js

const sessionList = document.getElementById("session-list");

const newChatButton = document.getElementById("new-chat-button");

const repoPanel = document.getElementById("repo-panel");
const repoForm = document.getElementById("repo-form");
const repoInput = document.getElementById("repo-url");
const cloneButton = document.getElementById("clone-button");
const repoStatus = document.getElementById("repo-status");

const chatPanel = document.getElementById("chat-panel");
const messageList = document.getElementById("message-list");

const messageForm = document.getElementById("message-form");
const messageInput = document.getElementById("message-input");
const sendButton = document.getElementById("send-button");

const typingIndicator = document.getElementById(
    "typing-indicator"
);

const activeRepositoryLabel = document.getElementById(
    "active-repository-label"
);


let activeSessionId = null;
let isBusy = false;


const csrfToken = document.querySelector(
    "#csrf-token-form input[name=csrfmiddlewaretoken]"
)?.value || "";

const sidebar = document.querySelector(".sidebar");

const sidebarToggle = document.getElementById(
    "sidebar-toggle"
);


function closeMobileSidebar() {
    sidebar.classList.remove("mobile-open");
}


sidebarToggle.addEventListener(
    "click",
    () => {
        sidebar.classList.toggle("mobile-open");
    }
);

// =============================================================
// API HELPERS
// =============================================================

async function apiRequest(url, options = {}) {

    const method = (
        options.method || "GET"
    ).toUpperCase();

    const headers = {
        "Accept": "application/json",
        ...(options.headers || {}),
    };

    if (method !== "GET") {

        headers["Content-Type"] = "application/json";

        headers["X-CSRFToken"] = csrfToken;
    }

    const response = await fetch(
        url,
        {
            ...options,
            method,
            headers,
        }
    );

    let data;

    try {
        data = await response.json();

    } catch {
        throw new Error(
            "The server returned an invalid response."
        );
    }

    if (!response.ok) {

        throw new Error(
            data.error || "The request failed."
        );
    }

    return data;
}


// =============================================================
// UI HELPERS
// =============================================================

function setBusy(value) {

    isBusy = value;

    cloneButton.disabled = value;
    sendButton.disabled = value;
    newChatButton.disabled = value;

    cloneButton.textContent = value
        ? "Please wait..."
        : "Start Investigation";

    typingIndicator.hidden = !(
        value && activeSessionId
    );
}


function showWelcome() {

    activeSessionId = null;

    repoPanel.hidden = false;
    chatPanel.hidden = true;

    activeRepositoryLabel.textContent = (
        "No repository selected"
    );

    messageList.innerHTML = "";

    repoStatus.textContent = "";
    repoStatus.className = "status-message";

    window.history.replaceState(
        {},
        "",
        "/chat/"
    );

    renderSessionSelection();
    closeMobileSidebar();
}


function showChat(session) {

    activeSessionId = session.id;

    repoPanel.hidden = true;
    chatPanel.hidden = false;

    activeRepositoryLabel.textContent = (
        session.title || session.repo_url
    );

    window.history.replaceState(
        {},
        "",
        `/chat/?session=${encodeURIComponent(session.id)}`
    );

    renderSessionSelection();

    messageInput.focus();
}


// =============================================================
// MESSAGE RENDERING
// =============================================================

function appendMessageText(container, text) {

    // Convert plain URLs into safe clickable links.
    const pattern = /https?:\/\/[^\s<>"']+/g;

    let lastIndex = 0;
    let match;

    while ((match = pattern.exec(text)) !== null) {

        let rawUrl = match[0];

        // Keep common sentence punctuation outside the URL.
        let trimmedUrl = rawUrl;

        while (
            /[.,;!?)\]]$/.test(trimmedUrl)
        ) {
            trimmedUrl = trimmedUrl.slice(0, -1);
        }

        const trailing = rawUrl.slice(
            trimmedUrl.length
        );

        container.appendChild(
            document.createTextNode(
                text.slice(lastIndex, match.index)
            )
        );

        if (trimmedUrl) {

            try {

                const parsedUrl = new URL(trimmedUrl);

                if (
                    parsedUrl.protocol === "http:"
                    || parsedUrl.protocol === "https:"
                ) {

                    const anchor = document.createElement("a");

                    anchor.href = trimmedUrl;
                    anchor.textContent = trimmedUrl;

                    anchor.target = "_blank";

                    anchor.rel = "noopener noreferrer";

                    anchor.className = "message-link";

                    container.appendChild(anchor);

                } else {

                    container.appendChild(
                        document.createTextNode(trimmedUrl)
                    );
                }

            } catch {

                container.appendChild(
                    document.createTextNode(trimmedUrl)
                );
            }
        }

        container.appendChild(
            document.createTextNode(trailing)
        );

        lastIndex = match.index + rawUrl.length;
    }

    container.appendChild(
        document.createTextNode(
            text.slice(lastIndex)
        )
    );
}


function appendMessage(message) {

    const wrapper = document.createElement("article");

    wrapper.className = (
        message.role === "user"
            ? "message-row user-message"
            : "message-row assistant-message"
    );

    const avatar = document.createElement("div");

    avatar.className = "message-avatar";

    avatar.textContent = (
        message.role === "user"
            ? "U"
            : "P"
    );

    const body = document.createElement("div");

    body.className = "message-body";

    const role = document.createElement("div");

    role.className = "message-role";

    role.textContent = (
        message.role === "user"
            ? "You"
            : "Pelorus"
    );

    const content = document.createElement("div");

    content.className = "message-content";

    appendMessageText(
        content,
        String(message.content || "")
    );

    body.appendChild(role);
    body.appendChild(content);

    wrapper.appendChild(avatar);
    wrapper.appendChild(body);

    messageList.appendChild(wrapper);

    messageList.scrollTop = messageList.scrollHeight;
}


function renderMessages(messages) {

    messageList.innerHTML = "";

    for (const message of messages) {
        appendMessage(message);
    }

    messageList.scrollTop = messageList.scrollHeight;
}


// =============================================================
// SESSION SIDEBAR
// =============================================================

function renderSessionSelection() {

    const buttons = sessionList.querySelectorAll(
        "[data-session-id]"
    );

    buttons.forEach(button => {

        button.classList.toggle(
            "active",
            button.dataset.sessionId === activeSessionId
        );

    });
}


function renderSessions(sessions) {

    sessionList.innerHTML = "";

    if (!sessions.length) {

        const empty = document.createElement("div");

        empty.className = "sidebar-empty";

        empty.textContent = "No previous investigations.";

        sessionList.appendChild(empty);

        return;
    }

    for (const session of sessions) {

        const button = document.createElement("button");

        button.type = "button";

        button.className = "session-button";

        button.dataset.sessionId = session.id;

        button.textContent = session.title;

        button.title = session.repo_url;

        button.addEventListener(
            "click",
            () => loadSession(session.id)
        );

        sessionList.appendChild(button);
    }

    renderSessionSelection();
}


async function loadSessions() {

    const data = await apiRequest(
        "/api/sessions/"
    );

    renderSessions(
        data.sessions || []
    );
    closeMobileSidebar();
}


// =============================================================
// LOAD A SELECTED SESSION
// =============================================================

async function loadSession(sessionId) {

    if (isBusy) {
        return;
    }

    try {

        const data = await apiRequest(
            `/api/sessions/${sessionId}/`
        );

        showChat(data.session);

        renderMessages(
            data.messages || []
        );

    } catch (error) {

        showWelcome();

        repoStatus.textContent = error.message;
        repoStatus.className = "status-message error";
    }
}


// =============================================================
// CREATE A NEW SESSION
// =============================================================

async function createSession(event) {

    event.preventDefault();

    if (isBusy) {
        return;
    }

    const repoUrl = repoInput.value.trim();

    if (!repoUrl) {

        repoStatus.textContent = (
            "Please provide a GitHub repository URL."
        );

        repoStatus.className = "status-message error";

        return;
    }

    setBusy(true);

    repoStatus.textContent = (
        "Cloning the repository and generating the initial report..."
    );

    repoStatus.className = "status-message loading";

    try {

        const data = await apiRequest(
            "/api/sessions/",
            {
                method: "POST",

                body: JSON.stringify({
                    repo_url: repoUrl,
                }),
            }
        );

        showChat(data.session);

        renderMessages(
            data.messages || []
        );

        repoInput.value = "";

        await loadSessions();

    } catch (error) {

        repoStatus.textContent = error.message;

        repoStatus.className = "status-message error";

    } finally {

        setBusy(false);
    }
}


// =============================================================
// SEND A MESSAGE
// =============================================================

async function sendMessage(event) {

    event.preventDefault();

    if (isBusy || !activeSessionId) {
        return;
    }

    const content = messageInput.value.trim();

    if (!content) {
        return;
    }

    // Display the user's message immediately.
    appendMessage({
        role: "user",
        content,
    });

    messageInput.value = "";

    messageInput.style.height = "auto";

    setBusy(true);

    try {

        const data = await apiRequest(
            `/api/sessions/${activeSessionId}/messages/`,
            {
                method: "POST",

                body: JSON.stringify({
                    content,
                }),
            }
        );

        appendMessage(
            data.assistant_message
        );

        await loadSessions();

    } catch (error) {

        const errorMessage = document.createElement("div");

        errorMessage.className = "chat-error";

        errorMessage.textContent = error.message;

        messageList.appendChild(errorMessage);

        messageList.scrollTop = messageList.scrollHeight;

    } finally {

        setBusy(false);

        messageInput.focus();
    }
}


// =============================================================
// NEW CHAT
// =============================================================

newChatButton.addEventListener(
    "click",
    showWelcome
);


// =============================================================
// FORM EVENTS
// =============================================================

repoForm.addEventListener(
    "submit",
    createSession
);

messageForm.addEventListener(
    "submit",
    sendMessage
);


// =============================================================
// TEXTAREA BEHAVIOUR
// =============================================================

messageInput.addEventListener(
    "input",
    () => {

        messageInput.style.height = "auto";

        messageInput.style.height = (
            Math.min(messageInput.scrollHeight, 180)
            + "px"
        );
    }
);


messageInput.addEventListener(
    "keydown",
    event => {

        if (
            event.key === "Enter"
            && !event.shiftKey
        ) {
            event.preventDefault();

            messageForm.requestSubmit();
        }
    }
);


// =============================================================
// INITIAL PAGE LOAD
// =============================================================

async function initializeChat() {

    try {

        await loadSessions();

        const params = new URLSearchParams(
            window.location.search
        );

        const requestedSession = params.get("session");

        if (requestedSession) {

            await loadSession(requestedSession);

        } else {

            showWelcome();
        }

    } catch (error) {

        showWelcome();

        repoStatus.textContent = error.message;

        repoStatus.className = "status-message error";
    }
}


initializeChat();