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


const appShell = document.querySelector(".app-shell");

function isMobileScreen() {
    return window.matchMedia("(max-width: 680px)").matches;
}

function closeMobileSidebar() {
    sidebar.classList.remove("mobile-open");
    updateSidebarToggle();
}

function updateSidebarToggle() {
    if (isMobileScreen()) {
        sidebarToggle.setAttribute(
            "aria-expanded",
            String(sidebar.classList.contains("mobile-open"))
        );
    } else {
        sidebarToggle.setAttribute(
            "aria-expanded",
            String(!appShell.classList.contains("sidebar-collapsed"))
        );
    }
}

sidebarToggle.addEventListener("click", () => {
    if (isMobileScreen()) {
        sidebar.classList.toggle("mobile-open");
    } else {
        appShell.classList.toggle("sidebar-collapsed");
    }

    updateSidebarToggle();
});

window.addEventListener("resize", () => {
    if (isMobileScreen()) {
        appShell.classList.remove("sidebar-collapsed");
    }

    closeMobileSidebar();
    updateSidebarToggle();
});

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


// =============================================================
// MARKDOWN RENDERING
// =============================================================

function isAllowedWebUrl(value) {
    try {
        const parsed = new URL(value, window.location.href);
        return parsed.protocol === "http:" || parsed.protocol === "https:";
    } catch {
        return false;
    }
}

function enhanceMarkdownLinks(container) {
    container.querySelectorAll("a[href]").forEach(anchor => {
        const href = anchor.getAttribute("href");

        // Keep only normal web links and same-page anchors.
        if (!href || !isAllowedWebUrl(href)) {
            anchor.removeAttribute("href");
            return;
        }

        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer nofollow";
        anchor.classList.add("markdown-link");
    });

    // External images are allowed only over HTTP(S).
    container.querySelectorAll("img[src]").forEach(image => {
        const src = image.getAttribute("src");

        if (!src || !isAllowedWebUrl(src)) {
            image.remove();
            return;
        }

        image.loading = "lazy";
        image.referrerPolicy = "no-referrer";
    });
}

function replaceMarkdownCheckboxes(container) {
    // Marked creates checkbox inputs for GitHub-style task lists.
    // Convert them to inert symbols so rendered answers cannot contain controls.
    container.querySelectorAll("input").forEach(input => {
        if (input.type !== "checkbox") {
            input.remove();
            return;
        }

        const marker = document.createElement("span");
        marker.className = "markdown-task-marker";
        marker.textContent = input.checked ? "☑" : "☐";
        marker.setAttribute(
            "aria-label",
            input.checked ? "Completed task" : "Incomplete task"
        );

        input.replaceWith(marker);
    });
}

function addCodeBlockTools(container) {
    container.querySelectorAll("pre > code").forEach(code => {
        const pre = code.parentElement;

        if (!pre || pre.parentElement?.classList.contains("markdown-code-wrap")) {
            return;
        }

        const wrapper = document.createElement("div");
        wrapper.className = "markdown-code-wrap";

        const toolbar = document.createElement("div");
        toolbar.className = "markdown-code-toolbar";

        const languageClass = Array.from(code.classList).find(
            className => className.startsWith("language-")
        );
        const language = languageClass
            ? languageClass.slice("language-".length)
            : "code";

        const languageLabel = document.createElement("span");
        languageLabel.className = "markdown-code-language";
        languageLabel.textContent = language;

        const copyButton = document.createElement("button");
        copyButton.type = "button";
        copyButton.className = "markdown-copy-button";
        copyButton.textContent = "Copy";
        copyButton.setAttribute("aria-label", "Copy code block");

        copyButton.addEventListener("click", async () => {
            const codeText = code.textContent || "";

            try {
                if (navigator.clipboard?.writeText) {
                    await navigator.clipboard.writeText(codeText);
                } else {
                    const temporary = document.createElement("textarea");
                    temporary.value = codeText;
                    temporary.setAttribute("readonly", "");
                    temporary.style.position = "fixed";
                    temporary.style.opacity = "0";
                    document.body.appendChild(temporary);
                    temporary.select();
                    const copied = document.execCommand("copy");
                    temporary.remove();

                    if (!copied) {
                        throw new Error("Clipboard access is unavailable.");
                    }
                }

                copyButton.textContent = "Copied";
                window.setTimeout(() => {
                    copyButton.textContent = "Copy";
                }, 1400);
            } catch (error) {
                console.warn("Could not copy code block:", error);
                copyButton.textContent = "Copy failed";
                window.setTimeout(() => {
                    copyButton.textContent = "Copy";
                }, 1600);
            }
        });

        toolbar.appendChild(languageLabel);
        toolbar.appendChild(copyButton);

        pre.parentNode.insertBefore(wrapper, pre);
        wrapper.appendChild(toolbar);
        wrapper.appendChild(pre);
        pre.classList.add("markdown-pre");
    });
}

function renderMarkdown(container, markdown) {
    const source = String(markdown || "");

    // If a CDN is unavailable, preserve the answer as safe readable text.
    // Both libraries must be present before we insert generated HTML.
    if (!window.marked || !window.DOMPurify) {
        appendMessageText(container, source);
        return;
    }

    try {
        const renderedHtml = window.marked.parse(source, {
            gfm: true,
            breaks: false,
            pedantic: false,
            // Agent output is data, not trusted HTML.
            html: false,
        });

        const safeHtml = window.DOMPurify.sanitize(renderedHtml, {
            USE_PROFILES: { html: true },
            FORBID_TAGS: [
                "style", "iframe", "object", "embed", "form",
                "button", "textarea", "select", "option",
                "link", "meta", "base",
            ],
            FORBID_ATTR: ["style"],
        });

        // DOMPurify sanitizes the parser output before it reaches the DOM.
        container.innerHTML = safeHtml;
        replaceMarkdownCheckboxes(container);
        enhanceMarkdownLinks(container);
        addCodeBlockTools(container);
    } catch (error) {
        console.error("Markdown rendering failed:", error);
        container.textContent = source;
    }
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

    const messageText = String(message.content || "");

    if (message.role === "assistant") {
        renderMarkdown(content, messageText);
    } else {
        // Keep user prompts as plain text while preserving clickable URLs.
        appendMessageText(content, messageText);
    }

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
        ".session-button"
    );

    buttons.forEach(button => {
        const isActive = button.dataset.sessionId === activeSessionId;

        button.classList.toggle("active", isActive);
        button.closest(".session-item")?.classList.toggle("active", isActive);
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
        const item = document.createElement("div");

        item.className = "session-item";
        item.dataset.sessionId = session.id;

        // Investigation title button
        const button = document.createElement("button");

        button.type = "button";
        button.className = "session-button";
        button.dataset.sessionId = session.id;
        button.textContent = session.title;
        button.title = session.repo_url;

        button.addEventListener("click", () => {
            loadSession(session.id);
        });

        // Delete button
        const deleteButton = document.createElement("button");

        deleteButton.type = "button";
        deleteButton.className = "delete-session-button";
        deleteButton.textContent = "×";
        deleteButton.title = "Delete investigation";
        deleteButton.setAttribute(
            "aria-label",
            `Delete investigation ${session.title}`
        );

        deleteButton.addEventListener("click", (event) => {
            event.stopPropagation();
            deleteSession(session.id, item, deleteButton);
        });

        item.appendChild(button);
        item.appendChild(deleteButton);

        sessionList.appendChild(item);
    }

    renderSessionSelection();
}

async function deleteSession(sessionId, item, button) {
    if (isBusy) {
        return;
    }

    const confirmed = window.confirm(
        "Are you sure you want to delete this investigation?\n\n" +
        "Its conversation history, repository memory, and cloned repository will be deleted permanently."
    );

    if (!confirmed) {
        return;
    }

    button.disabled = true;
    button.textContent = "...";

    try {
        await apiRequest(
            `/investigations/${encodeURIComponent(sessionId)}/delete/`,
            {
                method: "POST",
                body: JSON.stringify({}),
            }
        );

        // If the deleted investigation is currently open,
        // return to the new investigation screen.
        if (activeSessionId === sessionId) {
            showWelcome();
        }

        // Remove the deleted investigation from the sidebar.
        item.remove();

        // Show the empty state if no investigations remain.
        if (!sessionList.querySelector(".session-item")) {
            const empty = document.createElement("div");

            empty.className = "sidebar-empty";
            empty.textContent = "No previous investigations.";

            sessionList.appendChild(empty);
        }

    } catch (error) {
        alert(error.message);

        button.disabled = false;
        button.textContent = "×";
    }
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





